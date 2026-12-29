# E36.5 — VCENTER_API_DOWN

Depuis v3-spike/qa, exécuter `python3 -B -m unittest -v test_enterprise_proxy_gamma test_enterprise_proxy_ai_review test_enterprise_proxy_ai_ledger`.

Le proxy HTTP local simule une panne avec et sans rétablissement. Les réponses Analyst et Critic et la lecture du contexte sont simulées. GAMMA relit par HTTP la décision SQLite sans nouvelle inférence. Un avis favorable porte sur les quatre observations. Une abstention de Critic maintient UNKNOWN. Aucun de ces parcours ne démontre une cause ou une intervention Worker. Le catalogue Learn doit rester vide.

Le test PostgreSQL et Chromium est une régression séparée. Ni équipement VMware, ni DGX, ni installation OCI qualifiés. L4 HOLD / PROD DENY.
