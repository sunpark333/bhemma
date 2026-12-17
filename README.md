# channl

## Userbot setup for `/fdel`

`/fdel` uses a Telethon user session to join each registered channel, lets the
bot grant that account message-deletion rights, and deletes the latest post.
The bot must already have permission to invite members, promote admins, and
delete messages in each channel.

Create a Telegram API ID and API hash at <https://my.telegram.org>, then
generate a StringSession on a trusted computer:

```powershell
$env:TELEGRAM_API_ID="your-api-id"
$env:TELEGRAM_API_HASH="your-api-hash"
pip install -r requirements.txt
python generate_userbot_session.py
```

Enter the phone number and login code only in the local terminal. Add these
three values to the hosting provider's secret environment variables:

- `TELEGRAM_API_ID`
- `TELEGRAM_API_HASH`
- `TELEGRAM_USERBOT_SESSION` (the StringSession printed by the local script)

Never send the login code, 2FA password, or session string to a bot chat, and
never commit or log the session string. The bot does not save it in MongoDB.
Run `/fdel` as a configured bot admin after deploying the environment values.

The admin-only `/session` command checks whether the three secrets are present
and shows setup instructions when any are missing. It never displays their
values or collects Telegram login credentials.
