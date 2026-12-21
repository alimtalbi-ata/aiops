# GAMMA HD · Lenteur HTTP du 21 décembre 2026

**LAB synthétique · lecture seule · production interdite · L4 HOLD**

Extraire le ZIP de présentation de la CI GAMMA 1140. Ouvrir `GAMMA-1140.html` hors ligne à 1920 × 1080. Utiliser les flèches pour naviguer, cliquer pour agrandir et appuyer sur Échap pour revenir. Les images sont les originaux du navigateur sur le produit installé. La galerie elle-même ne contacte aucun service.

## Démonstration en trois vues

1. **Diagnostic** · Dans le LAB du [job natif](https://github.com/alimtalbi-ata/aiops/actions/runs/50697577840/job/156438817967), File → Charger le catalogue → `RUN-21CCEB0A51E95EA3` → Ouvrir le dossier enregistré. Montrer les deux nœuds du Twin, les quatre références annoncées, dont trois visibles. Le diagnostic à règles confirme un symptôme. Cause inconnue, décision opérationnelle DENY. Aucun vote IA frais affiché.
2. **Vérification** · Ouvrir la comparaison mesurée, lire les candidats persistés, sélectionner `RUN-C464880C2E2A9051` et cliquer sur « Vérifier le rétablissement mesuré ». Médianes HTTP de 10,507 → 120,890 → 10,548 ms. Lire la baisse de 110,342 ms et l’écart de +0,041 ms à la référence. L’action RESET_LAB_HTTP_DELAY vise uniquement la cible synthétique. Le retour à la référence ne démontre pas la causalité.
3. **Temporal** · Lire l’historique du même workflow, exécution `01a295e7-fd07-7c44-a6ed-981295d0cdc9`. Arrêter la présentation ici. Le job a ensuite échoué sur Grafana HISTORY_RANGE. Aucun écran complet de chronologie GAMMA, d’approbation Policy ou de Learn persistant n’est attesté par ce lot.

## Périmètre et vérification

[Enterprise #1140](https://github.com/alimtalbi-ata/aiops/pull/1140) `7b3b9c0b1d9d72a3209e8c60ccc960030e2e4c94` · [producteur 50677159799](https://github.com/alimtalbi-ata/aiops/actions/runs/50677159799) · [sonde Chromium du récepteur 9458777](https://github.com/alimtalbi-ata/aiops/blob/94587778dbae3e2b3cf088bc2607ee0281f60030/v3-spike/kit/release-lab/e17_demo_console_browser.py).

Depuis ce répertoire, avec les [reçus](https://github.com/alimtalbi-ata/aiops/actions/runs/50697577840/artifacts/17395425721) et [captures](https://github.com/alimtalbi-ata/aiops/actions/runs/50697577840/artifacts/17395465679) téléchargés sous leurs identifiants, exécuter `python3 -I build.py 17395425721.zip 17395465679.zip` puis `python3 test_viewer.py` avec Playwright et Chromium. Le script contrôle les empreintes des ZIP, les deux reçus communs, le produit, le récepteur, la BOM, le démon et les identifiants avant de réunir les PNG sans réencodage. La galerie réutilise [la présentation précédente](https://github.com/alimtalbi-ata/aiops/tree/74918620e0061d55593e99c5b224f279f1010053/docs/gamma/845-50640330916). Les preuves de l’ancien candidat restent séparées.
