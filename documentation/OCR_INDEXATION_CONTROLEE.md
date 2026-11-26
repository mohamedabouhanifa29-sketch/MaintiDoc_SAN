# Indexation contrôlée des transcriptions OCR approuvées

## Principe
Les six images originales restent dans Qdrant/CLIP. Une transcription approuvée par un superviseur n'est pas injectée dans l'index actif : elle passe d'abord par une **nouvelle paire de collections temporaires**, conservant le texte existant et toutes les images d'origine. L'empreinte SHA-256 de l'image est vérifiée par `agents/ocr_review.py`; seule la dernière décision humaine est prise en compte.

## Procédure de vérification
Depuis la racine de MaintiDoc_SAN :

```powershell
python rag/stage_approved_ocr.py
```

Cela effectue un dry-run sans créer de collection. Le rapport se trouve dans `data/evaluation/ocr_staging_candidate.json`.

Pour construire l'index **candidat uniquement** :
```powershell
python rag/stage_approved_ocr.py --apply
```

Le script copie les points existants avec leurs vecteurs, puis crée des embeddings BGE-M3 (1024 dimensions) uniquement pour les OCR approuvés. Il conserve 6 vecteurs d'images CLIP (512 dimensions). Il vérifie que les deux alias actifs n'ont pas changé. La sortie contient les noms et le nombre de points des collections candidates. Il refuse d'écraser une collection existante. Il ne faut pas le relancer en `--apply` sans examiner son rapport.

**Important :** ce script ne promeut jamais les nouvelles collections. La publication d'un candidat doit passer par un processus de validation humaine, mesure de qualité, sauvegarde et mécanisme de rollback. Le mécanisme existant de promotion est délibérément verrouillé sur ses versions et rapports historiques : il ne faut pas détourner ses fichiers de plan pour publier automatiquement l'OCR.

## Limites
La présence d'une transcription dans un index candidat ne prouve ni sa qualité sémantique ni une amélioration des métriques globales. La provenance et les citations sont conservées dans les métadonnées `image_element_id`, `page`, `source`, `reviewed_by`, `reviewed_at_utc`, `image_sha256`. Le jeu d'évaluation actuel ne couvre pas encore la nouvelle transcription. Aucune opération SAN réelle n'est permise.

## Benchmark complémentaire avant promotion

```powershell
python rag/evaluate_ocr_candidate.py
```

Ce test compare la collection de production et le candidat OCR sur les quatre questions annotées, avec le même embedding BGE-M3 et le même reranker. Il écrit `data/evaluation/ocr_candidate_metrics.json`. Les quatre questions n'ont **pas** été annotées spécialement pour les textes OCR, donc cette évaluation ne remplace pas une nouvelle annotation humaine OCR. Aucune promotion automatique n'est déclenchée.

## Contrôle ciblé du schéma FIG-01 (ajout du 26 novembre)

```powershell
python rag/evaluate_ocr_retrieval.py
```

Le script vérifie l'apparition de `P002-IMAGE-1-OCR` dans les dix résultats de recherche du candidat pour trois questions pédagogiques sur les fabrics, contrôleurs et supervision. Il inscrit les rangs dans `data/evaluation/ocr_specific_retrieval.json`. Les questions sont **exploratoires**, construites à partir du schéma déjà validé par l'humain ; ce rapport ne remplace ni les annotations de pertinence par un expert ni un accord de publication.

Pour préparer les autres images sans effacer les résultats existants :

```powershell
python rag/ocr_vision_images.py --limit 6
```

Toutes les nouvelles sorties ont le statut `HUMAN_REVIEW_REQUIRED` ; un superviseur peut ensuite les comparer à leurs images originales dans la page **Revue OCR**.
