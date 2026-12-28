"""Optional synthetic LAB references. Keep historical seed revisions unchanged."""
from enterprise_context import P, digest
from enterprise_corpus import version_row


def guides():
    for key, asset, title, text in (
        ("DNS", "DNS-PAR", "DNS failure rate and resolution latency",
         "Comparer le même nom sur deux résolveurs. Si les deux répondent vite, mesurer la connexion séparément."),
        ("TLS", "TLS-PAY", "TLS remaining validity days",
         "Comparer la date et la chaîne du certificat présenté avec le journal de négociation. Une échéance proche ne prouve aucun échec."),
        ("CACHE", "CACHE-PAY", "Cache connection failure rate",
         "Comparer une connexion depuis le service et une sonde témoin. Examiner le chemin client si seule la première échoue."),
        ("SAN", "SANVOL-PAR", "Storage SAN IO latency",
         "Vérifier le mapping du volume. Comparer les files de baie et les délais hôte avant toute attribution au contrôleur."),
    ):
        doc = version_row(dict(id="LAB-GUIDE-"+key, scope=[P+asset], title=title, text=text), 1, 1)
        yield dict(doc, sha256=digest(doc))
