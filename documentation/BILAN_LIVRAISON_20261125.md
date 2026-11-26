# Bilan d'exécution MaintiDoc SAN — 25 novembre 2026

## Périmètre et principes
Projet pédagogique SAN-LAB 2000, entièrement fictif. Aucun accès ni modification à une baie SAN réelle. Le dossier existant a été conservé. Les bases utilisateurs, tickets et journaux d'audit sont privées, non incluses dans le ZIP de rendu.

## Résultats observés
- Interface Docker `127.0.0.1:8502`, Qdrant `127.0.0.1:6333`, MLflow `127.0.0.1:5000` et Ollama sont disponibles.
- RAG cité : LUN → `P002-TEXT`. Safety Guard : suppression LUN refusée sans MCP. AL-03 → critique, MCP `get_alarm_info`, `P005-TABLE-1` et escalade humaine.
- Ticket `SAN-60992823C9` : `technicien1` crée, `admin` approuve ; `DRAFT_CREATED` et `HUMAN_APPROVED` présents dans le journal.
- Revue OCR : `P001-IMAGE-1` classée illisible ; `P002-IMAGE-1` transcrite et approuvée par `admin`.
- Dry-run + index isolé OCR : candidat texte `maintidoc_stage_text_66fad9655647` avec **19 points** (18 originaux + 1 transcription approuvée) ; candidat images `maintidoc_stage_images_66fad9655647` avec **6 points**. Entrée `P002-IMAGE-1-OCR` trouvée avec sa page 2 et sa provenance SHA-256.
- **Production inchangée** : `maintidoc_text` = 18, `maintidoc_images` = 6 ; alias actifs conservés. Audit collections physiques : **PASS**, zéro métadonnée manquante, zéro doublon.
- Tests unitaires Windows : **56 réussis sur 56** ; 17 contrôles Safety Guard réussis. Les expériences MLflow comportent trois runs.
- Le fichier de livraison est construit à partir des sources du dossier, sans secrets locaux ni données de comptes.

## Ce qui n'est pas démontré ou ne doit pas être déclaré achevé
- Promotion du nouvel index OCR : une nouvelle évaluation comparative et l'accord humain sont nécessaires. Le script de staging **ne publie jamais** automatiquement.
- Qualité OCR : une seule image a été validée textuellement sur six. Les autres doivent être revues selon leur contenu réel ; aucune transcription ne doit être inventée.
- Telegram réel : token et identifiants de chat non configurés. Les tests offline passent, mais pas de validation de transport externe.
- Serveur Streamlit Windows `8501` non lancé lors du dernier contrôle ; la version Docker `8502` reste saine.
- Mesures IR sur seulement quatre requêtes annotées, et ensemble exploratoire de dix-sept questions non validées humainement. Aucune preuve de généralisation, robustesse industrielle ni intégration à un SAN réel.
- La fréquence et le temps de réponse RAG complets sous charge n'ont pas été certifiés ; téléchargement initial des modèles et CPU influencent la latence.

## Commandes de contrôle
```powershell
cd C:\Users\ASUS\Desktop\MaintiDoc_SAN
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q
.\.venv\Scripts\python.exe rag\audit_qdrant.py
.\.venv\Scripts\python.exe rag\stage_approved_ocr.py
.\.venv\Scripts\python.exe rag\evaluate_ocr_candidate.py
.\.venv\Scripts\python.exe scripts\final_acceptance.py
.\.venv\Scripts\python.exe scripts\verify_delivery.py
```

## Résultat du benchmark OCR sur les quatre questions existantes

Comparaison production vs candidat OCR, avec BGE-M3 et le reranker de référence, mesurée le 25 novembre 2026 :

| Métrique | Production | Candidat OCR | Variation |
|---|---:|---:|---:|
| Recall@5 | 0,5967 | 0,5967 | 0 |
| MRR@10 | 1,0000 | 1,0000 | 0 |
| nDCG@5 | 0,8760 | 0,8760 | 0 |

Les quatre cas donnent les mêmes résultats. **Aucune régression détectée sur ce petit ensemble ; aucune amélioration démontrée non plus.** Le candidat n'est pas promu car il reste à établir un jeu de questions spécifique OCR et à obtenir la validation humaine.

## Complément du 26 novembre 2026

- Le script OCR reprend les images non encore traitées et sauvegarde son résultat image par image au lieu de remplacer les entrées précédentes. Une sortie Qwen reste toujours non approuvée.
- Page de revue : compteur des images en attente, des décisions `unreadable`, des transcriptions approuvées, et affichage du staging.
- Tests : **60/60 réussis**, 5 pages Streamlit rendues sans exception.
- Correction Dockerfile : suppression du passage par le requirements.txt historique Windows UTF-16 ; installation normalisée depuis requirements.docker.txt.
- Ne pas présenter les cinq revues manuelles restantes ni Telegram réel comme terminés sans leurs validations/identifiants.
