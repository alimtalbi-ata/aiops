# Candidat commun Storage + E32 — 12 décembre 2026

Base signée historique: `5fcc6c3ee0a60b9fa6d4349a19c92ac77fe23048`, producteur 48941315314. Aucun PASS d'installation transféré au nouveau candidat.
Parent source Storage: `5191ab983374a75ef17e87e7bb23972794017f44`. CI 48976364550 SUCCESS et recette services natifs 48976364661 SUCCESS, job 150638640031. Archive 16617287574 (815 octets, SHA256 ca9542cbf7ad4203b4957913b9f39b05d4115634c6f32dd77f482b5492bec2e4 déclaré par GitHub). RUN-1E9B8167F471F4CA, EVD-E9D5D7C9C46B2EB8. Core/Evidence/Twin HTTP et PostgreSQL réels, observation simulateur fixture, pas de modèles ni remédiation lors de cette recette.

Donneur E32: `cf00d419ed8ca0199dbbe4466e20a11eb08ab81a`, CI Owner packaging 48976488180 SUCCESS. Import de trois blobs exacts:
- e32_probe_windows.py : 23cbfd728a23b930c0a1409f6b6de8eddf47626b
- test_e32_probe_windows.py : 66caa675b4fec49df1d1355029432ba857c63293
- dependency_product_worker_campaign.py : e0656dcaac993d950096f164cb000383d28c9e28

Le Dockerfile Owner est identique. Le script producteur du donneur ne reprend pas le contrôle import offline de 5fcc6c3e : conserver le script de base fcda2af499232ecde9a11c378a9111c19b1b3c8b et son contrôle verify-e32-owner-writer-import.py. Aucune reprise en bloc des receivers historiques et aucun changement de leurs pins.

Portée: convergence source seulement; fenêtres de probes E32 (pas série continue, pas requalification Verify). La correction de capture native du receiver `35330bf0109ddf7923933f6407099d9409d207e3` a sa CI 48964206675 SUCCESS séparée; ne pas mélanger le receiver historique au producteur. Nouveau BOM/signature, qualification installée et preuve visuelle restent nécessaires. Le désaccord Qwen historique Storage reste DISPUTED, workflow 48968212313 FAIL officiel. Ne pas rejouer pour obtenir accord. HOLD L4, DENY production.
