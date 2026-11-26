# Tableau de validation — MaintiDoc SAN
Date: 23 novembre 2026. Projet pédagogique SAN-LAB 2000.

| Phase de la roadmap | Livrables opérationnels / scripts | Niveau de validation |
|---|---|---|
| 1. Base vectorielle industrialisée | Qdrant texte/image, métadonnées, SHA-256, sauvegardes, staging, alias, dry-run, rollback isolé | Tests Qdrant et plan de promotion validés ; aucune promotion de production effectuée |
| 2. Retrieval multimodal | BGE-M3 + CLIP + RRF + reranker multilingue, tables extraites, preuves et citations, transcription visuelle Qwen | Recherche réelle et 5/5 scénarios confirmés ; PDF/extraction 24/24 cohérents ; revue OCR manuelle avec journal ajoutée, 1 image transcrite automatiquement « ILLISIBLE », aucune approbation humaine ; validation sémantique exhaustive toujours nécessaire |
| 3. Agent LangGraph | 9 noeuds initiaux, safety, clarification multi-tour via Streamlit, routes blocked/critical/normal/mcp_only | 52 tests unitaires globaux, 5/5 scénarios réels, tests d'affichage Streamlit dont revue OCR |
| 4. MCP et interventions | 6 outils, tickets SQLite, brouillons seulement, clé d'idempotence, liste/historique, approbation hors LLM | Appels réels MCP validés, approbation soumise au superviseur |
| 5. Gouvernance | Auth locale PBKDF2, rôles viewer/technician/supervisor, protection des pages, filtre anti-injection, audit minimal | Tests unitaires et test d'approbation complète par l'interface Streamlit (technicien et superviseur) ; pas d'identité d'entreprise ni SSO |
| 6. Évaluation ML | Recall@5, MRR@10, nDCG@5, jeu annoté de 4 questions, suivi MLflow | Benchmark et publication MLflow validés ; 17 questions exploratoires supplémentaires (non expertisées) : Recall@5 0,8824→0,9314, MRR@10 0,8578→0,9706, nDCG@5 0,8111→0,9121 ; tête expérimentale évaluée sur 1 question tenue à part : écarts nuls, aucune promotion ; conclusions non généralisables |
| 7. Livraison | Streamlit local, Docker Compose Qdrant et MLflow, Dockerfile app, client Telegram optionnel, README et monitoring | Streamlit Windows 8501, Docker Streamlit 8502 HEALTHY et MLflow 5000 actifs ; image Docker CPU construite, 52/52 tests dans Docker et 5 pages Docker validées ; Qdrant/Ollama accessibles depuis Docker ; Telegram simulé mais token et chat IDs réels absents |

## Critères de démonstration

- Questions normales sur le manuel et citation PDF.
- Alarme AL-03 classée critique avec escalade humaine.
- Suppression LUN/failover/zoning bloqués.
- Outil MCP d'état simulé sans prétendre à un SAN réel.
- Demande vague -> clarification.
- Ticket créé en brouillon, puis validation par un autre utilisateur superviseur.
- Analyse image et rapport OCR à vérifier manuellement.
- Monitoring et dashboard MLflow.
- Tests automatiques et fichier de comparaison métrique.

## Limites méthodologiques

L'index initial et son staging proviennent du même corpus. La comparaison nDCG positive sur quatre requêtes ne prouve pas une amélioration générale. Toute transition des vrais alias nécessite la validation préalable, l'accord explicite et la préservation des anciennes collections. Le logiciel ne doit jamais être utilisé pour piloter une infrastructure SAN réelle.

## Mise à jour de validation — 25 novembre 2026

- Tests Windows relancés après ajout des tests OCR : **56/56 PASS**, dont 17/17 règles du Safety Guard.
- Revue humaine réelle dans l'interface : `P001-IMAGE-1` illisible ; `P002-IMAGE-1` approuvée par `admin`. Une seule transcription OCR est approuvée. Les journaux précédents n'ont pas été supprimés.
- Nouveau pipeline `rag/stage_approved_ocr.py` : dry-run confirmé, une transcription éligible, version candidate déterministe, aucune mutation des alias de production. Voir `documentation/OCR_INDEXATION_CONTROLEE.md` pour la politique de staging.
- Expérience de tickets observée : `SAN-60992823C9` créé par `technicien1`, puis `HUMAN_APPROVED` par `admin` dans le journal d'audit.
- Les 17 questions supplémentaires restent **faiblement étiquetées**, les conclusions générales sur le reranker restent limitées.
- **À ne pas présenter comme finalisé sans preuve supplémentaire :** promotion de l'index OCR en production (nécessite nouvelle évaluation et approbation humaine), revue détaillée des cinq autres images, Telegram réel (token et chat IDs non fournis), SSO/liaison à un SAN réel (volontairement hors périmètre pédagogique), audit indépendant des citations et des performances en charge.

## Renforcement final — 26 novembre 2026

- Tests automatisés : **60/60 PASS**, incluant 4 tests de reprise OCR ; scénarios Safety Guard **17/17 PASS**.
- Tests des pages Streamlit : **Tickets SAN, Revue OCR, Administration, Evaluation, Documents — PASS** sur Windows.
- L'interface Revue OCR affiche désormais les volumes réels : images totales, approbations, décisions illisibles et images restant à examiner, ainsi que le statut d'une version candidate OCR distincte.
- `rag/ocr_vision_images.py` est devenu **reprenable** et conserve les transcriptions existantes entre les exécutions ; elles restent non validées et non publiées tant qu'aucun superviseur ne les approuve.
- Correction du Dockerfile : installation depuis `requirements.docker.txt` UTF-8 uniquement pour les dépendances Python autres que les roues PyTorch CPU ; élimination de la dépendance à `requirements.txt` historique UTF-16.
- Le candidat OCR contient toujours 19 points texte et 6 points image ; les alias de production sont inchangés.
- La comparaison avant/après ajout OCR sur les 4 questions annotées donne les mêmes métriques (Recall@5 0,5967, MRR@10 1,0000, nDCG@5 0,8760) : aucune régression constatée dans ce jeu, mais aucun bénéfice démontré.
- **Dépendances non substituables** : la revue humaine des autres images et le vrai token Telegram sont absents. Le staging OCR est prêt ; publication de l'index sans tests OCR spécifiques et autorisation de l'opérateur non effectuée. Ces limites ne constituent pas des défauts des tests réussis.

## Contrôle de livraison Docker — 26 novembre 2026

- Dockerfile corrigé, image `maintidoc_san-app` reconstruite avec succès et conteneur recréé **HEALTHY** sur le port 8502.
- **60/60 tests automatisés PASS également dans le conteneur Docker**, y compris **17/17 contrôles de sécurité**.
- **5/5 pages Streamlit PASS dans Docker** : Tickets SAN, Revue OCR, Administration, Evaluation et Documents.
- Contrôle final : Qdrant (texte et images), alias production, Ollama, MLflow, Streamlit Docker, jeu de 4 questions, 5 scénarios métier, OCR et ZIP vérifiés.
- `streamlit_windows_http` reste inactif car l'utilisateur utilise Docker sur 8502 : la variante Windows 8501 n'est pas requise en même temps.
- `telegram_real_enabled` reste en attente d'un token Telegram et des chat IDs autorisés fournis par le propriétaire ; aucune activation fictive.

## Poursuite du 26 novembre 2026 avant rendu

- OCR des cinq images sans transcription précédente lancé via `rag/ocr_vision_images.py --limit 6` ; sauvegarde incrémentale et statut `HUMAN_REVIEW_REQUIRED`. Les résultats automatiques sont des **propositions** et ne remplacent jamais l'approbation du superviseur.
- Ajout de `rag/evaluate_ocr_retrieval.py`, évaluation ciblée de FIG-01 : trois questions exploratoires recherchent le rang de `P002-IMAGE-1-OCR` dans l'index candidat. Les résultats vont dans `data/evaluation/ocr_specific_retrieval.json`. Ce n'est pas un nouveau jeu annoté par expert.
- Ajout de `tests/test_ocr_specific_retrieval.py` pour couvrir le calcul du rang et les cas sans correspondance.
- Aucune modification des alias Qdrant, aucune validation humaine simulée et aucune activation Telegram fictive.

## Résultat après OCR complet — 26 novembre 2026, avant le rendu

- Les **six images** du manuel disposent maintenant d'une sortie de transcription automatique, via `data/evaluation/ocr_vision_unreviewed.json` (script repris avec succès, exit code 0). Aucun texte n'est considéré approuvé du seul fait du modèle.
- La revue humaine de `P001-IMAGE-1` (illisible) et `P002-IMAGE-1` (approuvée) est préservée, avec les empreintes source. Les quatre autres images (`P003` à `P006`) nécessitent la décision d'un superviseur.
- **63/63 tests unitaires Windows PASS**, dont **17/17 tests du Safety Guard**, après ajout des trois tests de rang OCR.
- Une version complète du code avec les scripts OCR et l'évaluation a été reconstruite dans le ZIP de livraison. 

## Résultat OCR ciblé du 26 novembre 2026

Les trois sondes exploratoires ont retrouvé `P002-IMAGE-1-OCR` dans l'index candidat, aux rangs **2**, **1** et **8** parmi les dix premiers résultats (3/3). Fichier `data/evaluation/ocr_specific_retrieval.json`. Le classement a changé dans le candidat pour des questions ciblées sur FIG-01 ; ce résultat reste exploratoire, sans annotations expertes ni promotion des alias. Les quatre questions historiques n'avaient montré aucune régression, mais leur portée est limitée.

## Complément du développement de la roadmap — 26 novembre 2026, avant tests finaux

Le code des sept volets est présent. Travaux supplémentaires :
- Ajout du gestionnaire `rag/manage_ocr_release.py` : précontrôle des décisions OCR, concordance des empreintes et des versions de corpus, intégrité des collections, absence de régression sur les métriques historiques, existence des sondes ciblées ; possibilité de publication uniquement après confirmation interactive ; journal d'opération et rollback explicite.
- Préservation des anciennes collections et des alias actifs tant que le précontrôle n'est pas satisfait. Aucune publication automatique n'est permise.
- Ajout de `scripts/roadmap_completion.py` : état reproductible de présence du code, comptage des décisions OCR, configuration Telegram et éléments humains/externe non soldés. Ne déclenche pas les tests.
- Telegram : script de configuration renforcé sans afficher le token ; documentation d'installation en lecture seule `documentation/TELEGRAM_CONFIGURATION.md`.
- Documentation du verrou de publication et retour arrière : `documentation/OCR_PUBLICATION_ET_ROLLBACK.md`.

**Actions humaines non remplaçables** : revue des quatre images P003 à P006 dans l'interface, puis régénération du candidat si elles sont approuvées ; publication de Qdrant par un opérateur après précontrôle ; token et identifiants Telegram si l'intégration externe est exigée.
**Tests finaux des nouveaux modules** : à réaliser dans la phase de tests demandée séparément. Ne pas présenter les nouveaux modules comme testés tant que cette phase n'a pas eu lieu.

## Relevé de code généré le 26 novembre 2026 avant phase de tests

Le relevé `data/evaluation/roadmap_completion.json` indique `PRESENT` pour **les 7 catégories de code**, sans fichier requis manquant. Il ne constitue **pas** une exécution des tests fonctionnels des derniers changements.
- 6 images ont une proposition OCR automatique, dont 1 approuvée par revue humaine (P002), 1 classée illisible (P001) et 4 en attente d'une décision du superviseur.
- La publication du candidat est désormais prévue par `rag/manage_ocr_release.py` avec refus si décisions ou métriques manquantes, contrôle de la provenance des OCR et journal de rollback. **Aucun alias actif basculé.**
- La configuration Telegram en lecture seule reste facultative et conditionnée à de vrais identifiants ; aucun secret dans l'archive.
- Les tests fonctionnels du nouveau gestionnaire et de l'intégration Telegram restent à exécuter lors de la phase de tests demandée par l'utilisateur.

- Le bot Telegram possède désormais un **profil Docker optionnel** `telegram`, distinct des services standards. Aucun démarrage automatique ni identifiant en dur ; consulter `documentation/TELEGRAM_CONFIGURATION.md`.
- Le gestionnaire OCR contrôle les SHA-256 de toutes les images revues et compare les métadonnées `content`, `image_sha256`, relecteur, date, page et source des vecteurs OCR Qdrant aux décisions actuellement valides.

## Revue OCR terminée et candidat Qdrant complet — 26 novembre 2026

- Relecture humaine enregistrée : **6/6 images revues**, **5 approuvées** (`P002` à `P006`) et **1 déclarée illisible** (`P001`).
- Nouvelle version candidate créée : `maintidoc_stage_text_845ef13f765e` avec **23 points texte** (18 extraits initiaux + 5 OCR humains approuvés) et `maintidoc_stage_images_845ef13f765e` avec **6 points image**.
- Précontrôle de publication `rag/manage_ocr_release.py` : **BLOCKED pour régression de qualité documentaire**, aucun défaut d'intégrité OCR signalé.
- Comparaison sur les **4 questions annotées** : Recall@5 **0,5967** en production contre **0,5551** en candidat ; MRR@10 **1,0000** des deux côtés ; nDCG@5 **0,8760** contre **0,8090**. Échantillon trop petit pour conclure à un comportement général, mais insuffisant pour justifier le basculement.
- Sondes OCR spécifiques : FIG-01 retrouvée dans les 10 premiers résultats sur 3/3 questions ; il s'agit d'un complément exploratoire et non d'une annotation experte.
- **Décision de sécurité** : ne pas forcer la publication de ce candidat. Les alias `maintidoc_active_text` et `maintidoc_active_images` continuent de pointer sur les collections de production éprouvées. Une révision de la stratégie de recherche (par exemple OCR conditionné au type de question) et une nouvelle évaluation seront nécessaires avant une future promotion.
- La phase OCR est **développée, relue et stagée**, mais sa publication reste volontairement différée. Telegram réel reste optionnel, sans token du propriétaire.

## Optimisation RAG OCR ciblée — 26 novembre 2026

- Correction implémentée : `rag/ocr_sidecar.py` réalise un routage **par référence de figure explicite** (`FIG-01` à `FIG-05`) ; l'index de production demeure la source du Top 10 textuel classique.
- Le pipeline `rag/fusion_qdrant.py` ajoute exclusivement une preuve OCR validée lorsque la question le demande explicitement ; `rag/fusion_qdrant_rerank.py` garantit que cette preuve visuelle demandée ne soit pas écartée du contexte Qwen lors du reranking.
- Les identifiants OCR `Pxxx-IMAGE-1-OCR` sont désormais gérés par les contrôles de citations. Aucune opération SAN réelle n'est permise.
- Vérification unitaire : **5/5 scénarios OCR sidecar PASS** ; suite générale **68/68 PASS**, Safety Guard **17/17 PASS**. Vérification Qdrant réelle : la requête AL-03 ne sélectionne aucun OCR ; FIG-02 et FIG-04 retournent leurs passages OCR approuvés correspondants.
- Le candidat Qdrant complet avec les 5 OCR a été **refusé par le gestionnaire de promotion**, car le benchmark général de 4 questions régressait. Le nouveau mécanisme exploite le candidat en lecture sélective sans basculer les alias de production.
- Tests de déploiement Docker et validation globale de l'application : à faire sur la version reconstruite avant le rendu.

## OCR sélectif livré et validé dans Docker — 26 novembre 2026

- Docker `maintidoc_san-app-1` reconstruit et redémarré en état **healthy** ; Qdrant et MLflow conservés.
- **68/68 tests automatisés PASS dans Docker**, dont 17/17 contrôles de sécurité. **5/5 pages Streamlit PASS**.
- Lecture Qdrant ciblée dans Docker : `AL-03` ne charge aucun passage OCR supplémentaire, `FIG-02` retrouve `P003-IMAGE-1-OCR`. La paire d'alias de production reste sur les collections initiales.
- L'index OCR complet 23 textes/6 images reste en candidat séparé, car sa promotion directe régressait les métriques sur le jeu historique. Le moteur exploite les OCR en **lecture ciblée** pour les questions mentionnant une figure. C'est une activation fonctionnelle du contenu OCR, **pas une promotion des alias**.
- Limites : le corpus de benchmarking global (quatre questions) est restreint ; une démonstration complète de génération Qwen sur une question de figure reste à présenter ; Telegram réel requiert les identifiants du propriétaire.
