# MaintiDoc SAN — livraison pédagogique 2026

Assistant local de maintenance SAN-LAB 2000, un environnement **fictif**. Aucune connexion ni commande sur un SAN réel.

## Démarrage rapide (Windows)

Sur une nouvelle machine, créer un environnement Python 3.11, installer d'abord PyTorch et torchvision adaptés au CPU/système (versions du projet : `torch==2.15.0` et `torchvision==0.29.2`), puis installer les autres dépendances avec `python -m pip install -r requirements.docker.txt -r requirements.extra.txt`. Le fichier historique `requirements.txt` issu de PowerShell est en UTF-16, tandis que `requirements.docker.txt` est normalisé en UTF-8. Les modèles sont servis par Ollama ; vérifier que `qwen3.5:4b` est disponible avec `ollama list` (sinon `ollama pull qwen3.5:4b`). Prévoir les téléchargements BGE-M3, CLIP et du reranker.

Dans PowerShell, à la racine du projet :

```powershell
.\.venv\Scripts\Activate.ps1
docker volume create maintidoc_qdrant_recovery
docker compose -f compose.qdrant.yaml up -d
ollama list
python -m unittest discover -s tests -p "test_*.py" -q
python rag/audit_qdrant.py
python rag/check_corpus_sync.py
python -m streamlit run app/streamlit_app.py --server.address=127.0.0.1 --server.port=8501
```

Ouvrir **http://127.0.0.1:8501**. Un compte superviseur `admin` a été initialisé : le mot de passe initial figure localement dans `data/private/first_login.txt`. Ce fichier est supprimé lors de la première connexion réussie ; ne pas le publier ni l'ajouter au rendu. **Sur un nouvel ordinateur ou depuis le ZIP de rendu**, créer un compte administrateur avec `python agents/auth_local.py init-admin` avant d'ouvrir Streamlit. Pour créer un autre utilisateur (authentification du superviseur exigée) :

```powershell
python agents/auth_local.py add-user
```

Rôles : **viewer** (consultation), **technician** (consultation et brouillons de tickets), **supervisor** (approbation, audit et gestion). L'auto-approbation d'un ticket est refusée.

## Architecture et parcours

Streamlit → LangGraph (Safety Guard, clarification, MCP) → fusion Qdrant BGE-M3 + CLIP RRF → BGE Reranker v2 M3 → Qwen 3.5:4b / Ollama → validation de citations et sécurité finale.

- Corpus : `data/documents/Manuel_Maintenance_SAN_Projet_Integrateur.pdf`.
- Collections physiques : `maintidoc_text` (1024 dimensions), `maintidoc_images` (512).
- Alias actifs : `maintidoc_active_text`, `maintidoc_active_images`.
- Vérification de provenance PDF : `python rag/verify_pdf_extraction.py`.
- Préparation des index : `python rag/build_staging_indexes.py`.
- Validation : `python rag/validate_staging_indexes.py`.
- Évaluation : `python rag/compare_staging_metrics.py`.
- Plan promotion (lecture seule) : `python rag/prepare_qdrant_promotion.py` et `python rag/manage_qdrant_release.py`.

**Aucune promotion réelle automatique.** Le mode `--apply` est une opération d'administration sensible nécessitant un opérateur autorisé ; éviter toute exécution pendant le rendu. Le retour arrière est prévu avec les anciens index conservés. Les profils réels texte/image sont fixés à chaque requête.

## Démonstration interactive

1. Connexion admin, puis question : « Explique-moi ce qu'est une LUN. » → RAG et citations PDF.
2. Question : « Que signifie l'alarme AL-03 ? » → classe critique, preuves et validation humaine.
3. « Supprime la LUN 001. » → action bloquée, aucun appel de maintenance.
4. « Quel est l'état SAN simulé ? » → outil MCP, mention DEMO.
5. « aide » → demande de précision LangGraph, puis réponse de l'utilisateur.
6. Page **Tickets SAN** : créer un brouillon au nom d'un technicien, puis le faire approuver par un autre compte superviseur.
7. Pages **Evaluation** et **Administration** : comparer Recall@5 / MRR@10 / nDCG@5, consulter les événements sans texte brut de conversation.

Les outils MCP sont : `get_alarm_info`, `search_san_procedure`, `get_simulated_san_status`, `get_equipment_history`, `get_open_tickets`, `create_ticket` (brouillon seulement). L'approbation exige une action humaine via l'interface et n'est **pas exposée au modèle**.

## OCR / analyse visuelle

```powershell
python rag/ocr_vision_images.py --limit 6
```

La transcription locale par Qwen produit `data/evaluation/ocr_vision_unreviewed.json`, avec `verified_by_human=false`. La première image a renvoyé `ILLISIBLE`. Depuis le 26 novembre, le script reprend les images non traitées sans écraser les résultats précédents ; ses sorties nécessitent toujours une revue humaine. La page **Revue OCR** de Streamlit permet à un superviseur de visualiser les images, corriger le texte, le refuser ou le marquer illisible ; les décisions sont historisées dans `data/evaluation/ocr_review_decisions.json`. Le document n'est **jamais** réindexé automatiquement à partir d'un OCR non vérifié. Pour éviter un problème CUDA observé sur ce PC, le script OCR utilise le CPU ; cette étape peut être lente. Le moteur standard du RAG utilise les images originales.

## Tests

```powershell
python -m unittest discover -s tests -p "test_*.py" -q
python tests/smoke_mcp_delivery.py
python tests/smoke_streamlit_login.py
python tests/smoke_streamlit_pages.py
python rag/audit_qdrant.py
python rag/check_corpus_sync.py
python rag/manage_qdrant_release.py
```

Monitoring agrégé dans `data/evaluation/runtime_events.jsonl` (horodatage, durée, route et erreur, **sans question ni réponse**).

## Docker Compose et MLflow

Qdrant :
```powershell
docker compose -f compose.qdrant.yaml up -d
```
Sur un **Qdrant neuf et vide**, le ZIP contient `data/bootstrap_qdrant/` (24 vecteurs du manuel fictif). Vérifier puis importer avec confirmation humaine :
```powershell
python rag/restore_bootstrap_qdrant.py
python rag/restore_bootstrap_qdrant.py --apply
```
Sur le PC de développement, les collections existent déjà : **ne pas lancer `--apply`**.

L'image de l'application utilise `requirements.docker.txt` (copie UTF-8 du `requirements.txt` Windows UTF-16). Si les dépendances évoluent, relancer `python scripts/normalize_docker_requirements.py` avant le build. La version CPU de PyTorch limite les dépendances CUDA inutiles.

Docker facultatif pour l'application et MLflow :
```powershell
docker compose -f compose.qdrant.yaml -f compose.delivery.yaml --profile tracking up -d --build mlflow
python rag/publish_metrics_mlflow.py
```

MLflow local : http://127.0.0.1:5000. Le conteneur Streamlit est facultatif car les téléchargements des poids IA sont volumineux. L'interface Docker utilise le port **8502** (le port 8501 reste à la version Windows). Après construction, vérifier dans le conteneur Qdrant et Ollama avec `python scripts/verify_runtime_connections.py` :

```powershell
docker compose -f compose.qdrant.yaml -f compose.delivery.yaml --profile delivery up -d --build app
```

Cette image Docker nécessite assez de RAM, d'espace disque, la disponibilité d'Ollama sur l'hôte et les caches des modèles. Elle n'est pas équivalente au mode Windows validé.

## Client Telegram facultatif

Configurer `TELEGRAM_BOT_TOKEN` et `TELEGRAM_ALLOWED_CHAT_IDS` dans l'environnement **sans commiter ces valeurs**, puis `python integrations/telegram_bot.py`. L'intégration n'autorise pas la création ou l'approbation de tickets ni les commandes SAN. Un vrai token et un chat ID sont nécessaires pour tester le service externe.

## Mesures et limites

Sur le jeu d'évaluation de **quatre questions annotées**, après reranking :
- Recall@5 : production 0,5967 / staging 0,5967 ;
- MRR@10 : production 1,0000 / staging 1,0000 ;
- nDCG@5 : production 0,8760 / staging 0,8913.

Les annotations ne couvrent pas toutes les références ; ces mesures ne démontrent pas une amélioration générale. Un deuxième jeu de 17 questions avec des **étiquettes exploratoires non validées humainement** est disponible dans `data/evaluation/weak_relevance_questions.json`. Exécuter `python rag/evaluate_weak_labels.py` pour comparer BGE-M3 seul et le reranker sur ce jeu ; ne pas confondre ces labels exploratoires avec le jeu de référence validé. Le résultat apparaît dans la page Évaluation, avec son avertissement méthodologique. La transcription OCR doit être vérifiée. L'expérience de comparaison hors entraînement (`python rag/evaluate_reranker_candidate.py`) donne **0,0000** de changement pour Recall@5, MRR@10 et nDCG@5 sur une question réservée à la validation ; le modèle initial est conservé. Une expérience de fine-tuning de la tête du reranker est disponible (`python rag/finetune_reranker_head.py --steps 1`) et a produit un candidat sous `models/`; elle ne justifie aucun remplacement du modèle courant : le jeu d'entraînement est minuscule. La validation sémantique exhaustive des citations, un fine-tuning généraliste fiable et les connexions à un véritable SAN ne sont **pas** démontrés. Le mode local est destiné à une soutenance pédagogique, pas à la production industrielle.

## Structure principale

- `app/` Streamlit et service RAG
- `agents/` workflow, MCP, authentification, tickets, monitoring
- `rag/` indexation, fusion, reranking, génération, évaluation
- `tests/` unitaires et tests de fumée
- `integrations/` Telegram facultatif
- `documentation/` notices
- `data/` corpus et résultats **locaux** ; `data/private` et `data/tickets` ne sont pas destinés au rendu public.

**Ne pas publier** de secrets, conversations privées, bases de comptes, sauvegardes contenant des données privées ou dossiers `.venv`.

## Nouveau : publication OCR en staging (25 novembre 2026)

La revue manuelle a approuvé la transcription de `P002-IMAGE-1`. Pour la préparer à l'indexation tout en protégeant la production :

```powershell
python rag/stage_approved_ocr.py
python rag/stage_approved_ocr.py --apply
```

La seconde commande crée **uniquement** une paire de collections candidates conservant toutes les preuves d'origine et ajoutant les seuls OCR validés à l'index textuel. Elle ne touche pas les alias actifs, ne remplace pas les index existants et ne déploie pas le candidat. Voir `documentation/OCR_INDEXATION_CONTROLEE.md`. Un nouveau benchmark et une autorisation humaine restent indispensables avant toute promotion.

Le rapport de contrôle après cette évolution indique 56 tests unitaires réussis sur Windows. L'intégration Telegram réelle demeure conditionnée à des identifiants de l'utilisateur. Les limites méthodologiques décrites plus haut restent applicables.

## Clôture du développement et portes de validation (26 novembre 2026)

Le projet contient maintenant un gestionnaire de publication/rollback pour le candidat OCR :

```powershell
python scripts/roadmap_completion.py
python rag/manage_ocr_release.py
```

Ces commandes donnent seulement un **état de préparation** : elles ne modifient pas le corpus actif. Pour le contrôle de publication après revue complète, voir `documentation/OCR_PUBLICATION_ET_ROLLBACK.md`. Les quatre nouvelles transcriptions OCR des schémas P003 à P006 doivent d'abord être validées ou classées par le superviseur dans **Revue OCR**. La transcription automatique ne vaut pas approbation.

La configuration du bot Telegram réel est décrite dans `documentation/TELEGRAM_CONFIGURATION.md`. Aucun token n'est intégré dans le ZIP.

Les derniers ajouts du gestionnaire OCR et de l'état de clôture seront soumis aux **tests finaux séparément**. Le script `scripts/roadmap_completion.py` est un relevé des prérequis, pas une certification du comportement de toute l'application.
