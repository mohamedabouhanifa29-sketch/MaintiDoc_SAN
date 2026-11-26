# Publication contrôlée de l'index OCR — MaintiDoc SAN

## Objectif
La recherche RAG continue d'interroger les alias Qdrant de production tant qu'aucune publication n'a été confirmée. Les transcriptions générées automatiquement ne sont **jamais** publiées sans revue humaine. Les anciennes collections ne sont pas supprimées.

## À faire par le superviseur dans Streamlit
1. Ouvrir **Revue OCR**, comparer chaque image à la proposition Qwen et approuver/corriger, refuser ou marquer l'image non textuelle/illisible.
2. Les six images doivent posséder une décision traçable. Actuellement, `P001-IMAGE-1` est illisible et `P002-IMAGE-1` approuvée ; les quatre restantes demandent encore une décision réelle.
3. Si de nouvelles transcriptions sont approuvées, régénérer un **nouveau** candidat OCR et son benchmark. Le candidat précédent ne doit jamais être considéré à jour après une nouvelle revue.

## Contrôle de préparation (sans modification)
Depuis la racine du dépôt :
```powershell
python rag/manage_ocr_release.py
```

Le statut `BLOCKED` explique les preuves manquantes : revue, cohérence de l'empreinte de contenu, existence et dimensions des collections, métriques historiques et sondes OCR spécifiques. Le statut `READY_FOR_EXPLICIT_APPROVAL` signifie **éligible**, pas automatiquement publié.

## Bascule explicite et retour arrière
```powershell
python rag/manage_ocr_release.py --promote
```
La commande refuse de publier en cas de prévalidation incomplète. Si le précontrôle est admissible, elle exige de saisir exactement `PUBLIER OCR`. Le journal de publication est conservé dans `data/evaluation/release_journal/ocr_release_<id>.json` et les alias texte/image sont basculés atomiquement.

Pour revenir à la version précédente, saisir l'identifiant du journal **COMMITTED** :
```powershell
python rag/manage_ocr_release.py --rollback <journal_id>
```
Puis taper exactement `ROLLBACK OCR`.

Ce mécanisme impose une **confirmation interactive de l'opérateur**, mais ne réalise pas lui-même une seconde authentification par rôle. L'approbation des transcriptions est, elle, réservée au superviseur dans Streamlit.

## Limites d'évaluation
Le jeu historique compte seulement quatre questions annotées ; les trois nouvelles questions FIG-01 sont exploratoires et ne constituent pas un benchmark expert. Aucune amélioration générale n'est prouvée. L'environnement SAN-LAB 2000 est simulé, aucun accès à une baie réelle.

## Décision du 26 novembre 2026 : OCR sélectif sans bascule des alias

La revue humaine des **six images** est désormais terminée : cinq transcriptions approuvées (P002 à P006), une image classée illisible (P001). Un candidat OCR contient 23 passages texte et 6 images. Sur les quatre questions annotées, sa publication directe dégradait le Recall@5 de 0,5967 à 0,5551 et le nDCG@5 de 0,8760 à 0,8090. Cette promotion est donc **volontairement BLOQUÉE**.

**Alternative activée dans le code RAG :** `rag/ocr_sidecar.py`, utilisé par `rag/fusion_qdrant.py`. Les questions ordinaires conservent strictement leur recherche dans les 18 passages de production. Seules les demandes qui nomment explicitement `FIG-01` à `FIG-05` interrogent les transcriptions OCR approuvées dans le candidat séparé. Avant usage, le système vérifie la cohérence de l'empreinte des décisions humaines, les alias de production, les identifiants exacts et l'égalité de la provenance. Les résultats OCR certifiés sont transmis comme preuves textuelles supplémentaires au reranker et reçoivent un emplacement garanti dans les cinq éléments du contexte Qwen pour une question explicitement visuelle.

Les citations comme `P003-IMAGE-1-OCR` sont autorisées uniquement si elles figurent réellement dans les preuves documentaires de la réponse. Le Safety Guard, les contrôles de citations et le contrôle humain existants restent actifs.

**La collection OCR candidate n'est pas promue dans les alias de production : elle est exploitée en lecture ciblée**. C'est un choix architectural pour préserver les performances générales, et non une affirmation de non-régression clinique/statistique sur un échantillon de quatre questions.
