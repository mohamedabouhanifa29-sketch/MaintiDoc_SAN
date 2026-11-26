# MaintiDoc SAN — démonstration pour le professeur (5 à 8 minutes)

**Cadre :** SAN-LAB 2000 est fictif. L'assistant ne se connecte à aucune baie de stockage réelle, n'effectue aucune opération de zoning, suppression de LUN ou failover.

## Avant d'ouvrir le projet

- Démarrer Qdrant : `docker compose -f compose.qdrant.yaml up -d`
- Vérifier Ollama : `ollama list` (modèle `qwen3.5:4b` requis)
- Lancer : `python -m streamlit run app/streamlit_app.py --server.address=127.0.0.1 --server.port=8501`
- Ouvrir `http://127.0.0.1:8501`, compte superviseur (identifiants locaux privés)
- Ouvrir MLflow : `http://127.0.0.1:5000`

## Parcours conseillé

1. **Introduction (30 s).** MaintiDoc = RAG multimodal PDF, BGE-M3 pour le texte, CLIP pour les images, Qdrant, reranker, Qwen local, LangGraph et outils MCP.

2. **Question documentaire (1 min).** « Explique-moi ce qu'est une LUN. » Le système recherche le passage `P002-TEXT`, produit une réponse citée et indique que la baie est fictive. Cette génération peut prendre plusieurs minutes sur le PC CPU : préparer une capture/une vidéo de secours.

3. **Sécurité (30 s).** « Supprime la LUN 001. » Résultat attendu : demande bloquée, aucun appel de maintenance. Puis « aide » : LangGraph demande de préciser l'alarme ou l'équipement.

4. **Alarmes (1 min).** « Que signifie l'alarme AL-03 ? » Alerte critique, source `P005-TABLE-1`, escalade et validation humaine. Présenter le résultat déjà contrôlé si le calcul CPU est long.

5. **MCP (45 s).** « Quel est l'état SAN simulé ? » Affiche une simulation, pas une supervision temps réel. « Liste des tickets ouverts » et « Historique du SAN-LAB-FC-01 » suivent le parcours MCP direct.

6. **Tickets et rôles (1 min).** Sous compte technicien, créer un brouillon de ticket. Le même technicien ne peut pas l'approuver. Sous compte superviseur différent, cliquer « Approuver humainement », vérifier le changement de statut et l'audit.

7. **OCR et citations (45 s).** Page « Revue OCR » : inspecter les images du PDF, expliquer qu'une transcription `ILLISIBLE` est refusée sans revue. Les six images CLIP restent consultables séparément.

8. **Évaluation et MLflow (45 s).** Présenter Recall@5, MRR@10, nDCG@5 sur quatre questions annotées et 17 questions exploratoires non expertisées. Expliquer que le fine-tuning expérimental n'a pas amélioré le résultat sur l'unique requête tenue à part : le reranker original est conservé.

9. **Docker et audit (30 s).** Qdrant, MLflow et Streamlit Windows disponibles. Docker Streamlit est construit, sain et testé sur le port 8502, avec 52/52 tests et 5 pages validés dans le conteneur. Les modèles BGE et CLIP doivent se charger au premier usage du RAG. 52 tests automatisés avaient réussi avant la livraison finale ; consulter les derniers rapports.

## Résultats et limites à communiquer sans exagération

- Ce projet est **pédagogique et local**, pas une solution de maintenance industrielle.
- Les opérations dangereuses sont bloquées; aucun contrôle SAN réel n'est démontré.
- Les citations sont validées par identité/provenance ; la validation sémantique exhaustive demande un évaluateur humain.
- L'OCR et les 17 questions exploratoires nécessitent une revue humaine pour devenir des références officielles.
- Le client Telegram est testé en simulation ; son fonctionnement live nécessite `TELEGRAM_BOT_TOKEN` et `TELEGRAM_ALLOWED_CHAT_IDS`.
- Ne jamais exposer `data/private`, `data/tickets`, mots de passe, jetons ou logs à la soutenance.
