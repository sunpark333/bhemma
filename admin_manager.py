# admin_manager.py - Admin management functionality
import logging
import secrets
import time
import asyncio
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes
import html

logger = logging.getLogger(__name__)

class AdminManager:
    def __init__(self, db):
        self.db = db
        self.pending_find_bans = {}

    async def add_admin_to_channels(self, update: Update, context: ContextTypes.DEFAULT_TYPE, target_user_id: int):
        """Add user as admin to all registered channels"""
        try:
            # Get all registered channels
            channels = self.db.get_registered_channels()
            
            if not channels:
                await update.message.reply_text("❌ No channels registered yet.")
                return
            
            success_count = 0
            failed_channels = []
            
            await update.message.reply_text(f"🔄 Adding user {target_user_id} as admin to {len(channels)} channels...")
            
            for channel in channels:
                channel_id = channel[0]
                channel_name = channel[1] or f"Channel {channel_id}"
                
                try:
                    # Promote user to admin in the channel
                    await context.bot.promote_chat_member(
                        chat_id=channel_id,
                        user_id=target_user_id,
                        can_change_info=True,
                        can_post_messages=True,
                        can_edit_messages=True,
                        can_delete_messages=True,
                        can_invite_users=True,
                        can_restrict_members=True,
                        can_pin_messages=True,
                        can_promote_members=False,
                        can_manage_chat=True,
                        can_manage_video_chats=True
                    )
                    
                    success_count += 1
                    logger.info(f"✅ Successfully added user {target_user_id} as admin in channel {channel_name}")
                    
                except Exception as e:
                    error_msg = str(e)
                    logger.error(f"❌ Failed to add admin in channel {channel_name}: {error_msg}")
                    failed_channels.append(f"{channel_name} (ID: {channel_id}) - {error_msg}")
            
            # Prepare result message
            result_message = f"📊 Admin Addition Results:\n\n"
            result_message += f"✅ Successfully added to: {success_count} channels\n"
            result_message += f"❌ Failed to add to: {len(failed_channels)} channels\n"
            
            if failed_channels:
                result_message += f"\n📋 Failed Channels:\n"
                for i, failed_channel in enumerate(failed_channels[:10], 1):  # Show first 10 failures
                    result_message += f"{i}. {failed_channel}\n"
                
                if len(failed_channels) > 10:
                    result_message += f"... and {len(failed_channels) - 10} more channels\n"
            
            await update.message.reply_text(result_message)
            
            # Log the action
            bot_instance = context.bot_data.get('bot_instance')
            if bot_instance and hasattr(bot_instance, 'activity_logger'):
                await bot_instance.activity_logger.log_admin_addition(
                    context, 
                    update.effective_user.id, 
                    update.effective_user.username,
                    target_user_id,
                    success_count,
                    len(failed_channels)
                )
                    
        except Exception as e:
            logger.error(f"Error in add_admin_to_channels: {e}")
            await update.message.reply_text("❌ Error processing admin addition request.")

    async def remove_admin_from_channels(self, update: Update, context: ContextTypes.DEFAULT_TYPE, target_user_id: int):
        """Remove user as admin from all registered channels"""
        try:
            # Get all registered channels
            channels = self.db.get_registered_channels()
            
            if not channels:
                await update.message.reply_text("❌ No channels registered yet.")
                return
            
            success_count = 0
            failed_channels = []
            
            await update.message.reply_text(f"🔄 Removing admin rights for user {target_user_id} from {len(channels)} channels...")
            
            for channel in channels:
                channel_id = channel[0]
                channel_name = channel[1] or f"Channel {channel_id}"
                
                try:
                    # Demote user from admin in the channel
                    await context.bot.promote_chat_member(
                        chat_id=channel_id,
                        user_id=target_user_id,
                        can_change_info=False,
                        can_post_messages=False,
                        can_edit_messages=False,
                        can_delete_messages=False,
                        can_invite_users=False,
                        can_restrict_members=False,
                        can_pin_messages=False,
                        can_promote_members=False,
                        can_manage_chat=False,
                        can_manage_video_chats=False
                    )
                    
                    success_count += 1
                    logger.info(f"✅ Successfully removed admin rights for user {target_user_id} in channel {channel_name}")
                    
                except Exception as e:
                    error_msg = str(e)
                    logger.error(f"❌ Failed to remove admin rights in channel {channel_name}: {error_msg}")
                    failed_channels.append(f"{channel_name} (ID: {channel_id}) - {error_msg}")
            
            # Prepare result message
            result_message = f"📊 Admin Removal Results:\n\n"
            result_message += f"✅ Successfully removed from: {success_count} channels\n"
            result_message += f"❌ Failed to remove from: {len(failed_channels)} channels\n"
            
            if failed_channels:
                result_message += f"\n📋 Failed Channels:\n"
                for i, failed_channel in enumerate(failed_channels[:10], 1):
                    result_message += f"{i}. {failed_channel}\n"
                
                if len(failed_channels) > 10:
                    result_message += f"... and {len(failed_channels) - 10} more channels\n"
            
            await update.message.reply_text(result_message)
            
            # Log the action
            bot_instance = context.bot_data.get('bot_instance')
            if bot_instance and hasattr(bot_instance, 'activity_logger'):
                await bot_instance.activity_logger.log_admin_removal(
                    context, 
                    update.effective_user.id, 
                    update.effective_user.username,
                    target_user_id,
                    success_count,
                    len(failed_channels)
                )
                    
        except Exception as e:
            logger.error(f"Error in remove_admin_from_channels: {e}")
            await update.message.reply_text("❌ Error processing admin removal request.")

    async def find_user_in_channels(self, update: Update, context: ContextTypes.DEFAULT_TYPE, target_user_id: int):
        """Find a user in registered channels and offer to ban them from matches."""
        try:
            channels = self.db.get_registered_channels()
            if not channels:
                await update.message.reply_text("❌ No channels registered yet.")
                return

            status_message = await update.message.reply_text(
                f"🔎 Searching for user {target_user_id} in {len(channels)} channels..."
            )
            found_channels = []
            unavailable_channels = 0

            for channel in channels:
                channel_id, channel_name, channel_username, _, _, _, _ = channel
                try:
                    member = await context.bot.get_chat_member(
                        chat_id=channel_id,
                        user_id=target_user_id
                    )
                    is_member = (
                        member.status in {"creator", "administrator", "member"}
                        or (
                            member.status == "restricted"
                            and getattr(member, "is_member", False)
                        )
                    )
                    if is_member:
                        found_channels.append({
                            'channel_id': channel_id,
                            'channel_name': channel_name or f"Channel {channel_id}",
                            'channel_username': channel_username
                        })
                except BadRequest as e:
                    if "user not found" in str(e).lower():
                        continue
                    unavailable_channels += 1
                    logger.warning(
                        f"Could not check user {target_user_id} in channel {channel_id}: {e}"
                    )
                except Exception as e:
                    unavailable_channels += 1
                    logger.warning(
                        f"Could not check user {target_user_id} in channel {channel_id}: {e}"
                    )

            now = time.time()
            for token, pending in list(self.pending_find_bans.items()):
                if pending['expires_at'] <= now:
                    del self.pending_find_bans[token]

            if not found_channels:
                response = f"❌ User {target_user_id} was not found in any accessible channel."
                if unavailable_channels:
                    response += f"\n⚠️ Could not check {unavailable_channels} channel(s)."
                await status_message.edit_text(response)
                return

            token = secrets.token_urlsafe(8)
            self.pending_find_bans[token] = {
                'requester_id': update.effective_user.id,
                'user_id': target_user_id,
                'channels': found_channels,
                'expires_at': now + 900,
                'processing': False
            }

            heading = f"🔎 User <code>{target_user_id}</code> found in {len(found_channels)} channel(s):"
            if unavailable_channels:
                heading += f"\n⚠️ Could not check {unavailable_channels} channel(s)."

            lines = []
            for channel in found_channels:
                channel_name = html.escape(channel['channel_name'])
                line = f"• <b>{channel_name}</b> — <code>{channel['channel_id']}</code>"
                if channel['channel_username']:
                    username = channel['channel_username'].lstrip('@')
                    channel_link = html.escape(f"https://t.me/{username}", quote=True)
                    line += f' — <a href="{channel_link}">Open</a>'
                lines.append(line)

            chunks = []
            current_chunk = heading
            for line in lines:
                if len(current_chunk) + len(line) + 1 > 3500:
                    chunks.append(current_chunk)
                    current_chunk = line
                else:
                    current_chunk += f"\n{line}"
            if current_chunk:
                chunks.append(current_chunk)

            keyboard = InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    f"🚫 Ban user {target_user_id} in these channels",
                    callback_data=f"findban:{token}"
                )
            ]])

            await status_message.edit_text(
                chunks[0],
                parse_mode='HTML',
                disable_web_page_preview=True,
                reply_markup=keyboard if len(chunks) == 1 else None
            )
            for index, chunk in enumerate(chunks[1:], 1):
                await update.message.reply_text(
                    chunk,
                    parse_mode='HTML',
                    disable_web_page_preview=True,
                    reply_markup=keyboard if index == len(chunks) - 1 else None
                )

        except Exception as e:
            logger.error(f"Error finding user {target_user_id} in channels: {e}")
            await update.message.reply_text("❌ Error searching registered channels.")

    async def ban_found_user(self, update: Update, context: ContextTypes.DEFAULT_TYPE, token: str):
        """Ban the found user only in channels recorded by the /find search."""
        query = update.callback_query
        pending = self.pending_find_bans.get(token)

        if not pending or pending['expires_at'] <= time.time():
            self.pending_find_bans.pop(token, None)
            await query.answer("This search has expired. Run /find again.", show_alert=True)
            return

        if pending['requester_id'] != query.from_user.id:
            await query.answer("Only the admin who ran /find can use this button.", show_alert=True)
            return

        if pending['processing']:
            await query.answer("This ban request is already being processed.", show_alert=True)
            return

        pending['processing'] = True
        await query.answer()
        try:
            await query.edit_message_text(
                f"🚫 Banning user {pending['user_id']} in {len(pending['channels'])} channel(s)..."
            )
        except Exception as e:
            pending['processing'] = False
            logger.error(f"Could not update /find ban status message: {e}")
            await query.message.reply_text(
                "❌ Could not start the ban operation. Please tap the button again."
            )
            return

        failed_channels = []
        successful_bans = 0
        channels_to_ban = pending['channels']
        for channel in channels_to_ban:
            try:
                await context.bot.ban_chat_member(
                    chat_id=channel['channel_id'],
                    user_id=pending['user_id']
                )
                successful_bans += 1
            except Exception as e:
                logger.error(
                    f"Failed to ban user {pending['user_id']} in "
                    f"{channel['channel_name']} ({channel['channel_id']}): {e}"
                )
                failed_channels.append(channel)

        try:
            bot_instance = context.bot_data.get('bot_instance')
            if bot_instance and hasattr(bot_instance, 'activity_logger'):
                await bot_instance.activity_logger.log_ban_operation(
                    context=context,
                    operation="ban",
                    user_id=pending['user_id'],
                    total_channels=len(channels_to_ban),
                    successful=successful_bans,
                    failed=len(failed_channels),
                    admin_id=query.from_user.id,
                    admin_username=query.from_user.username
                )
        except Exception as e:
            logger.error(f"Error logging /find ban operation: {e}")

        result = (
            f"🚫 <b>Ban results for user <code>{pending['user_id']}</code></b>\n"
            f"✅ Banned in: {successful_bans} channel(s)\n"
            f"❌ Failed: {len(failed_channels)} channel(s)"
        )

        retry_keyboard = None
        if failed_channels:
            pending['channels'] = failed_channels
            pending['processing'] = False
            result += "\n\n⚠️ Failed channels remain available for retry."
            retry_keyboard = InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    f"🔁 Retry failed bans ({len(failed_channels)})",
                    callback_data=f"findban:{token}"
                )
            ]])
        else:
            del self.pending_find_bans[token]

        if failed_channels:
            for channel in failed_channels[:10]:
                result += (
                    f"\n• {html.escape(channel['channel_name'])} "
                    f"(<code>{channel['channel_id']}</code>)"
                )
            if len(failed_channels) > 10:
                result += f"\n...and {len(failed_channels) - 10} more"

        try:
            await query.edit_message_text(
                result,
                parse_mode='HTML',
                reply_markup=retry_keyboard
            )
        except Exception as e:
            logger.error(f"Could not update /find ban result message: {e}")
            await query.message.reply_text(
                result,
                parse_mode='HTML',
                reply_markup=retry_keyboard
            )

    async def delete_latest_channel_posts(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Delete the latest channel post recorded by the bot for each channel."""
        try:
            channels = self.db.get_registered_channels()
            if not channels:
                await update.message.reply_text("❌ No channels registered yet.")
                return

            status_message = await update.message.reply_text(
                f"🗑️ Deleting the latest tracked post in {len(channels)} channels..."
            )
            deleted = 0
            already_missing = 0
            failed = []
            untracked = []

            for channel in channels:
                channel_id, channel_name, _, _, _, _, _ = channel
                latest_post = self.db.get_latest_channel_post(channel_id)
                if not latest_post:
                    untracked.append(channel_name or str(channel_id))
                    continue

                message_id = latest_post['message_id']
                try:
                    await context.bot.delete_message(
                        chat_id=channel_id,
                        message_id=message_id
                    )
                    self.db.clear_latest_channel_post(channel_id, message_id)
                    deleted += 1
                except BadRequest as e:
                    if "message to delete not found" in str(e).lower():
                        self.db.clear_latest_channel_post(channel_id, message_id)
                        already_missing += 1
                    else:
                        failed.append(channel_name or str(channel_id))
                        logger.error(
                            f"Failed to delete tracked post {message_id} in "
                            f"{channel_id}: {e}"
                        )
                except Exception as e:
                    failed.append(channel_name or str(channel_id))
                    logger.error(
                        f"Failed to delete tracked post {message_id} in "
                        f"{channel_id}: {e}"
                    )

                await asyncio.sleep(0.3)

            result = (
                "🗑️ <b>/fdel results</b>\n"
                f"✅ Deleted: {deleted}\n"
                f"ℹ️ Already missing: {already_missing}\n"
                f"❌ Failed: {len(failed)}\n"
                f"⚠️ No tracked post: {len(untracked)}\n\n"
                "Only posts observed after tracking was enabled can be targeted. "
                "Telegram Bot API cannot retrieve channel history; posts made while "
                "the bot was offline may not be tracked."
            )

            if failed:
                result += "\n\n<b>Failed channels:</b>\n" + "\n".join(
                    f"• {html.escape(name)}" for name in failed[:15]
                )
                if len(failed) > 15:
                    result += f"\n...and {len(failed) - 15} more"
            if untracked:
                result += "\n\n<b>Untracked channels:</b>\n" + "\n".join(
                    f"• {html.escape(name)}" for name in untracked[:15]
                )
                if len(untracked) > 15:
                    result += f"\n...and {len(untracked) - 15} more"

            await status_message.edit_text(result, parse_mode='HTML')
            try:
                bot_instance = context.bot_data.get('bot_instance')
                if bot_instance and hasattr(bot_instance, 'activity_logger'):
                    await bot_instance.activity_logger.log_activity(
                        context=context,
                        activity_type="FORCE_DELETE",
                        details=(
                            f"Deleted {deleted}, already missing {already_missing}, "
                            f"failed {len(failed)}, untracked {len(untracked)}"
                        ),
                        user_id=update.effective_user.id,
                        username=update.effective_user.username
                    )
            except Exception as e:
                logger.error(f"Error logging /fdel operation: {e}")

        except Exception as e:
            logger.error(f"/fdel error: {e}")
            await update.message.reply_text("❌ Error deleting latest tracked channel posts.")
