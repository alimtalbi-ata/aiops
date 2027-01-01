# GAMMA LAB — alignement des avis Analyst et Critic

Depuis v3-spike/vertical, lancer `python gamma_advisory_score.py > advisory.json` pour vérifier le périmètre hors ligne. Les 24 variantes avec piste attendue restent NOT_RUN et le ratio reste nul au sens JSON (null).

Avec deux services locaux distincts déjà configurés selon le contrat de test_enterprise_comparison.py, utiliser `python gamma_advisory_score.py --providers providers.json > advisory.json`. La campagne complète de 301 variantes sollicite les modèles avant sélection des 24 cas évaluables. Conserver les avis et les empreintes avec la révision testée. Les modèles reçoivent les observations numériques, sans les réponses attendues.

ALIGNED exige la même ressource, la même métrique et les mêmes références de signaux pour les deux rôles. OTHER_ALERT désigne un autre choix, éventuellement une alerte valide. Le ratio compare ALIGNED au total ALIGNED + OTHER_ALERT. Toujours lire le nombre d’accords comparables sur le total des cibles et la distribution complète. Un seul accord comparable sur 24 peut donner 100 %. Les contestations, abstentions, références incohérentes et appels incomplets restent séparés.

La mesure décrit la concordance avec une piste d’investigation. Elle ne démontre ni causalité, ni qualité du texte RAG, ni indépendance des modèles. Les accords simulés des tests unitaires vérifient uniquement le calcul. LAB, PROD DENY, L4 HOLD.
