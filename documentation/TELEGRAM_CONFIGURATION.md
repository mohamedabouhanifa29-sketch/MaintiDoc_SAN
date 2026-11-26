# Intégration Telegram — optionnelle, lecture seule

Le client `integrations/telegram_bot.py` est implémenté. Il n'ouvre ni ticket, ni approbation, ni opération SAN ; il ne traite que les messages d'une liste de discussions explicitement autorisées. Les réponses rappellent que SAN-LAB 2000 est une simulation.

## Prérequis réels
Un propriétaire du projet doit créer un bot dans Telegram avec **@BotFather**, récupérer lui-même le jeton secret et relever l'identifiant numérique d'un chat autorisé. Les secrets ne doivent pas être placés dans le ZIP, le README ou le code.

## Démarrer sur le PC Windows
Dans **sa propre session PowerShell**, le propriétaire configure :
```powershell
$env:TELEGRAM_BOT_TOKEN = Read-Host "Token du bot Telegram"
$env:TELEGRAM_ALLOWED_CHAT_IDS = Read-Host "Identifiants numeriques des chats autorises, separes par des virgules"
python scripts/check_telegram_config.py
python integrations/telegram_bot.py
```
Le token saisi est présent dans la mémoire du processus et de cette session PowerShell ; éviter le partage d'écran et ne jamais l'imprimer. Fermer cette session ou effacer les variables ensuite.

## Sécurité
- Autoriser uniquement les chats connus, refuser les messages hors allowlist.
- Aucune commande de suppression, failover ou modification de zoning n'est exposée.
- La réponse de l'IA passe par le Safety Guard ; une demande dangereuse reste refusée.
- La configuration est volontairement **non renseignée** dans le projet de rendu.
- L'absence de token signifie `NON_CONFIGURÉ`, pas un échec de développement du chatbot.
- L'intégration au réseau Telegram doit être démontrée seulement après avoir reçu les secrets réels et consenti au transport externe des messages.

## Variante Docker (profil optionnel)
Le bot peut aussi fonctionner dans son propre service Docker. Il reste arrêté lors du démarrage normal des profils `delivery` et `tracking`.

Après avoir configuré les deux variables d'environnement uniquement dans la session PowerShell de l'opérateur :
```powershell
docker compose -f compose.qdrant.yaml -f compose.delivery.yaml --profile telegram up -d telegram
```

Arrêt :
```powershell
docker compose -f compose.qdrant.yaml -f compose.delivery.yaml --profile telegram stop telegram
```

Ne pas lancer simultanément plusieurs clients `getUpdates` avec le même token (Windows et Docker), pour éviter les conflits de polling. Aucune variable Telegram n'est nécessaire au fonctionnement des trois services normaux de MaintiDoc.
