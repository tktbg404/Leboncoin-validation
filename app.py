from flask import Flask, request
from twilio.rest import Client
import hashlib, secrets, time, json
import os
app = Flask(__name__)
tokens = {}
LOG_FILE = "demo_logs.json"

TWILIO_SID = os.environ.get("TWILIO_SID")
TWILIO_TOKEN = os.environ.get("TWILIO_TOKEN")
TWILIO_NUMERO = "+4915888623971"

def h(t):
    return hashlib.sha256(t.encode()).hexdigest()

def log(entry):
    entry["ts"] = time.time()
    try:
        data = json.load(open(LOG_FILE))
    except FileNotFoundError:
        data = []
    data.append(entry)
    json.dump(data, open(LOG_FILE, "w"), indent=2)

def envoyer_sms(numero_destinataire, lien):
    client = Client(TWILIO_SID, TWILIO_TOKEN)
    client.messages.create(
        body=f"Your verification link: {lien}",
        from_=TWILIO_NUMERO,
        to=numero_destinataire
    )

@app.route("/demo/generer/<transaction_id>/<vendeur_id>")
def generer(transaction_id, vendeur_id):
    numero = request.args.get("numero")
    nom = request.args.get("nom", "Utilisateur")
    base_url = request.args.get("base_url", "http://localhost:5000")
    t = secrets.token_urlsafe(32)
    tokens[h(t)] = (transaction_id, vendeur_id, time.time() + 600, nom)
    lien = f"{base_url}/confirmer/{t}"
    log({"action": "lien_cree", "transaction": transaction_id, "vendeur": vendeur_id})
    if numero:
        envoyer_sms(numero, lien)
        return f"SMS envoyé à {numero} avec le lien : {lien}"
    return f"Aucun numéro fourni. Lien : <a href='{lien}'>{lien}</a>"

@app.route("/confirmer/<t>")
def page_confirmation(t):
    data = tokens.get(h(t))
    if not data or time.time() > data[2]:
        log({"action": "lien_invalide_ou_expire", "token_hash": h(t)})
        return "<h2 style='font-family:sans-serif;text-align:center;margin-top:3em;'>Ce lien n'est plus valide.</h2>", 410

    transaction_id, vendeur_id, expiry, nom = data
    phrase = f"Je confirme et certifie être le propriétaire du compte Leboncoin de {nom}"

    return f"""
    <!DOCTYPE html>
    <html lang="fr">
    <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Confirmation vendeur — leboncoin</title>
    <style>
        body {{
            font-family: -apple-system, 'Segoe UI', Roboto, sans-serif;
            background: #f5f5f5;
            margin: 0;
            padding: 0;
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 100vh;
        }}
        .card {{
            background: white;
            border-radius: 16px;
            box-shadow: 0 4px 24px rgba(0,0,0,0.08);
            max-width: 440px;
            width: 90%;
            padding: 32px 28px;
            text-align: center;
        }}
        .logo {{
            font-weight: 800;
            font-size: 26px;
            color: #ff6e14;
            margin-bottom: 8px;
        }}
        .logo span {{ color: #222; }}
        h1 {{
            font-size: 19px;
            color: #222;
            margin: 16px 0 8px;
        }}
        p.sub {{
            color: #666;
            font-size: 14px;
            margin-bottom: 24px;
        }}
        .phrase-box {{
            background: #fff4ec;
            border: 1px solid #ffd6b3;
            border-radius: 10px;
            padding: 14px;
            font-size: 14px;
            color: #b84d00;
            margin-bottom: 18px;
            text-align: left;
        }}
        input[type=text] {{
            width: 100%;
            box-sizing: border-box;
            padding: 12px 14px;
            border: 1px solid #ddd;
            border-radius: 10px;
            font-size: 14px;
            margin-bottom: 18px;
        }}
        button {{
            width: 100%;
            background: #ff6e14;
            color: white;
            border: none;
            padding: 14px;
            border-radius: 10px;
            font-size: 15px;
            font-weight: 600;
            cursor: pointer;
        }}
        button:hover {{ background: #e65f00; }}
        .txid {{
            margin-top: 18px;
            font-size: 12px;
            color: #999;
        }}
    </style>
    </head>
    <body>
        <div class="card">
            <div class="logo">le<span>boncoin</span></div>
            <h1>Confirmation du vendeur</h1>
            <p class="sub">Pour sécuriser cette vente, merci de confirmer votre identité.</p>
            <div class="phrase-box">« {phrase} »</div>
            <form method="POST" action="/confirmer/{t}">
                <input type="text" name="phrase" placeholder="Recopiez la phrase ci-dessus" required>
                <button type="submit">Confirmer</button>
            </form>
            <div class="txid">Référence transaction : {transaction_id}</div>
        </div>
    </body>
    </html>
    """

@app.route("/confirmer/<t>", methods=["POST"])
def valider(t):
    data = tokens.get(h(t))
    if not data or time.time() > data[2]:
        log({"action": "echec_confirmation", "token_hash": h(t)})
        return "Échec.", 410

    transaction_id, vendeur_id, expiry, nom = data
    phrase_attendue = f"Je confirme et certifie être le propriétaire du compte Leboncoin de {nom}"
    phrase_saisie = request.form.get("phrase", "").strip()

    if phrase_saisie != phrase_attendue:
        log({"action": "phrase_incorrecte", "transaction": transaction_id, "saisi": phrase_saisie})
        return "<p style='font-family:sans-serif;text-align:center;margin-top:3em;'>La phrase ne correspond pas exactement. <a href=''>Réessayer</a></p>", 400

    tokens.pop(h(t), None)
    log({"action": "confirmation_reussie", "transaction": transaction_id, "vendeur": vendeur_id, "phrase_confirmee": phrase_saisie})
    return "<h2 style='font-family:sans-serif;text-align:center;margin-top:3em;color:#ff6e14;'>Confirmé, merci !</h2>"

@app.route("/demo/logs")
def voir_logs():
    try:
        return json.load(open(LOG_FILE))
    except FileNotFoundError:
        return []

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)