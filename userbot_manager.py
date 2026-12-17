import asyncio
import html
import logging
import os

from telegram import Update
from telegram.ext import ContextTypes
from telethon import TelegramClient, functions
from telethon.errors import UserAlreadyParticipantError
from telethon.sessions import StringSession

logger = logging.getLogger(__name__)


class UserbotConfigurationError(Exception):
    """Raised when the hosted userbot session is missing or invalid."""


class UserbotChannelManager:
    def __init__(self, database):
        self.db = database
        self._lock = asyncio.Lock()

    def _get_credentials(self):
        api_id = os.getenv("TELEGRAM_API_ID", "")
        api_hash = os.getenv("TELEGRAM_API_HASH", "")
        session = os.getenv("TELEGRAM_USERBOT_SESSION", "")
        if not api_id or not api_hash or not session:
            raise UserbotConfigurationError(
                "Set TELEGRAM_API_ID, TELEGRAM_API_HASH, and "
                "TELEGRAM_USERBOT_SESSION in the hosting secrets."
            )

        try:
            api_id_value = int(api_id)
            if api_id_value <= 0:
                raise ValueError("API ID must be positive.")
            return api_id_value, api_hash, session
        except ValueError as e:
            raise UserbotConfigurationError(
                "TELEGRAM_API_ID must be a positive numeric value."
            ) from e

    async def delete_latest_posts(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        channels = self.db.get_registered_channels()
        if not channels:
            await update.message.reply_text("❌ No channels registered yet.")
            return

        status_message = await update.message.reply_text(
            f"🔐 Connecting userbot and processing {len(channels)} channels..."
        )

        try:
            api_id, api_hash, session = self._get_credentials()
        except UserbotConfigurationError as e:
            await status_message.edit_text(
                f"❌ Userbot is not configured.\n\n{e}\n"
                "Generate the session on a trusted device; never send login codes "
                "or the session string in this bot chat."
            )
            return

        async with self._lock:
            try:
                client = TelegramClient(StringSession(session), api_id, api_hash)
            except Exception as e:
                logger.error("Could not load TELEGRAM_USERBOT_SESSION: %s", e)
                await status_message.edit_text(
                    "❌ Could not load the saved userbot session. "
                    "Generate a new session and update the hosting secret."
                )
                return

            deleted = 0
            no_messages = 0
            joined = 0
            promoted = 0
            failed = []

            try:
                await client.connect()
                if not await client.is_user_authorized():
                    raise UserbotConfigurationError(
                        "The saved userbot session is unauthorized. Generate and "
                        "configure a new session."
                    )

                user = await client.get_me()
                await client.get_dialogs(limit=None)
                for index, channel in enumerate(channels, 1):
                    channel_id, channel_name, username, _, _, _, _ = channel
                    name = channel_name or str(channel_id)
                    invite_link = None

                    try:
                        if username:
                            entity = await client.get_entity(username.lstrip("@"))
                            try:
                                await client(functions.channels.JoinChannelRequest(entity))
                                joined += 1
                            except UserAlreadyParticipantError:
                                pass
                        else:
                            invite = await context.bot.create_chat_invite_link(
                                chat_id=channel_id,
                                name="fdel-userbot",
                                member_limit=1,
                                creates_join_request=False
                            )
                            invite_link = invite.invite_link
                            invite_hash = invite_link.rsplit("/", 1)[-1].lstrip("+")
                            try:
                                updates = await client(
                                    functions.messages.ImportChatInviteRequest(invite_hash)
                                )
                                joined += 1
                                entity = updates.chats[0] if updates.chats else None
                            except UserAlreadyParticipantError:
                                entity = await client.get_entity(int(channel_id))

                            if entity is None:
                                entity = await client.get_entity(int(channel_id))

                        member = await context.bot.get_chat_member(
                            chat_id=channel_id,
                            user_id=user.id
                        )
                        has_delete_rights = (
                            member.status == "creator"
                            or (
                                member.status == "administrator"
                                and getattr(member, "can_delete_messages", False)
                            )
                        )
                        if not has_delete_rights:
                            await context.bot.promote_chat_member(
                                chat_id=channel_id,
                                user_id=user.id,
                                can_delete_messages=True
                            )
                            promoted += 1

                        messages = await client.get_messages(entity, limit=1)
                        if not messages:
                            no_messages += 1
                        else:
                            await client.delete_messages(
                                entity,
                                [messages[0].id],
                                revoke=True
                            )
                            deleted += 1

                    except Exception as e:
                        failed.append((name, str(e)))
                        logger.error(
                            f"/fdel userbot failed for channel {channel_id}: {e}"
                        )
                    finally:
                        if invite_link:
                            try:
                                await context.bot.revoke_chat_invite_link(
                                    chat_id=channel_id,
                                    invite_link=invite_link
                                )
                            except Exception as e:
                                logger.warning(
                                    f"Could not revoke temporary invite for "
                                    f"{channel_id}: {e}"
                                )

                    if index % 5 == 0:
                        await status_message.edit_text(
                            f"🔄 Userbot progress: {index}/{len(channels)}\n"
                            f"✅ Deleted: {deleted} | ❌ Failed: {len(failed)}"
                        )
                    await asyncio.sleep(0.3)

            except UserbotConfigurationError as e:
                await status_message.edit_text(f"❌ {e}")
                return
            except Exception as e:
                logger.exception("Could not run /fdel with userbot")
                await status_message.edit_text(
                    f"❌ Userbot operation stopped: {str(e)[:300]}"
                )
                return
            finally:
                if client.is_connected():
                    try:
                        await client.disconnect()
                    except Exception as e:
                        logger.warning("Could not disconnect userbot client cleanly: %s", e)

        result = (
            "🗑️ <b>/fdel results</b>\n"
            f"✅ Latest posts deleted: {deleted}\n"
            f"📭 Channels with no posts: {no_messages}\n"
            f"👥 Userbot joined: {joined}\n"
            f"🛡️ Userbot granted delete rights: {promoted}\n"
            f"❌ Failed channels: {len(failed)}"
        )
        for name, reason in failed[:10]:
            result += (
                f"\n• {html.escape(name[:80])}: "
                f"{html.escape(reason[:100])}"
            )
        if len(failed) > 10:
            result += f"\n...and {len(failed) - 10} more"

        await status_message.edit_text(result, parse_mode="HTML")
