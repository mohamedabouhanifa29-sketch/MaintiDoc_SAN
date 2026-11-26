
# MaintiDoc SAN
## Assistant intelligent de maintenance SAN

### 1. Présentation

MaintiDoc SAN est un assistant pédagogique de maintenance
des réseaux de stockage SAN (Storage Area Network).

Il combine :
- RAG multimodal
- Intelligence artificielle générative
- Base vectorielle Qdrant
- Orchestration LangGraph
- Outils MCP
- Contrôle de sécurité (Safety Guard)

L'application permet de rechercher des informations
techniques dans un manuel pédagogique et de produire
des réponses accompagnées de références documentaires.

Le projet utilise exclusivement un environnement SAN
fictif nommé SAN-LAB 2000.

### 2. Objectifs

- Faciliter la consultation de documentation SAN.
- Exploiter des preuves textuelles et visuelles.
- Produire des réponses en français.
- Vérifier les identifiants des citations PDF.
- Simuler des consultations techniques via MCP.
- Identifier les situations critiques.
- Bloquer les opérations SAN sensibles.
- Proposer une interface interactive.

### 3. Stack technique

| Composant | Technologie |
|---|---|
| Langage | Python 3.11 |
| Interface | Streamlit |
| Orchestration | LangGraph |
| Modèle génératif | Qwen 3.5:4b |
| Serveur de modèles | Ollama |
| Embeddings textuels | BAAI/bge-m3 |
| Embeddings visuels | OpenCLIP ViT-B-32 |
| Base vectorielle | Qdrant |
| Fusion des résultats | Reciprocal Rank Fusion |
| Reranking | BAAI/bge-reranker-v2-m3 |
| Communication outils | Model Context Protocol |
| Tests | unittest |
| Conteneurisation | Docker Compose |

### 4. Architecture du système

1. L'utilisateur pose une question dans Streamlit.
2. LangGraph exécute le Safety Guard initial.
3. Les opérations sensibles sont bloquées.
4. Le serveur MCP pédagogique est interrogé si nécessaire.
5. Certaines simulations validées suivent la route mcp_only.
6. Les autres questions déclenchent la recherche RAG.
7. BGE-M3 et CLIP produisent les vecteurs de recherche.
8. Qdrant retourne les passages et références pertinentes.
9. La fusion RRF combine les résultats.
10. BGE Reranker reclasse les preuves textuelles.
11. Qwen génère une réponse documentaire.
12. Les citations PDF sont contrôlées.
13. Le Safety Guard final vérifie la réponse.
14. Streamlit affiche la réponse, les sources et les alertes.

### 5. Routes LangGraph

#### blocked
Refus des opérations sensibles : suppression de LUN,
modification du zoning et failover non autorisé.

#### mcp_only
Réponse déterministe fondée sur un outil MCP de simulation
dont la provenance est validée.

#### normal
Recherche documentaire avec Qdrant, reranking,
génération Qwen et validation des citations.

#### critical
Traitement des situations critiques, notamment AL-03,
avec obligation de validation humaine.

### 6. Outils MCP

- get_alarm_info
- search_san_procedure
- get_simulated_san_status

Les outils sont pédagogiques et ne réalisent aucune
modification sur un équipement SAN réel.

### 7. Validation documentaire

Les citations retournées par Qwen sont comparées aux
identifiants présents dans les preuves Qdrant.

Certaines variantes de format peuvent être normalisées,
notamment ID:PAGE lorsque la page correspond à la preuve.

Les références inconnues sont rejetées.

Cette validation structurelle ne garantit pas à elle seule
que chaque affirmation est sémantiquement justifiée.

### 8. Sécurité

Le Safety Guard distingue :
- Les questions documentaires normales.
- Les situations critiques nécessitant une escalade.
- Les opérations sensibles devant être bloquées.

Aucune commande de modification SAN réelle n'est exécutée.

### 9. Évaluation

Résultats obtenus pendant le développement :

- 15 tests unittest réussis sur 15.
- 17 scénarios de sécurité réussis sur 17.
- 4 scénarios fonctionnels réussis sur 4,
  consolidés à partir de plusieurs exécutions.

Ces résultats concernent les scénarios évalués et
ne représentent pas une garantie exhaustive.

### 10. Performances

Première mesure RAG complète : 214,272 secondes.

Mesure après optimisation Qwen : 163,894 secondes.

Gain observé sur ces deux mesures : environ 23,5 %.

Des variations ont été constatées selon la charge du PC.

Le lancement des processus Python et le chargement
des modèles représentent une part importante du coût.

### 11. Limites

- Corpus documentaire pédagogique de petite taille.
- Aucune connexion à une infrastructure SAN réelle.
- Aucun diagnostic opérationnel en temps réel.
- Ressources matérielles locales limitées.
- Temps de réponse documentaire encore élevé.
- Classification de certaines requêtes par règles.
- Vérification sémantique des citations non automatisée.

### 12. Perspectives

- Réutiliser les modèles déjà chargés en mémoire.
- Élargir le corpus documentaire.
- Améliorer la détection des requêtes visuelles.
- Ajouter des évaluations sémantiques.
- Renforcer les tests de sécurité.
- Mesurer les performances sur un matériel plus puissant.

### 13. Conclusion

MaintiDoc SAN démontre l'intégration de techniques
de RAG multimodal, d'IA générative et d'orchestration
agentique dans un environnement pédagogique sécurisé.

Le système facilite l'accès à la documentation et
distingue les réponses documentaires, les simulations
et les demandes sensibles.
v