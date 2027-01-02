"""Bounded text retrieval. No access to scenario identities, labels, scores or asset rules."""
from collections import Counter
from math import log
from enterprise_hybrid import tokens, grams, cosine

# A bilingual, word-level vocabulary for English telemetry and French documentation.
# No scenario keys, case-specific weights, reference IDs or mandatory inclusions.
VOCAB = {
    'healthy': 'sante disponibles sondes', 'heartbeat': 'pulsation', 'host': 'hote',
    'health': 'sante etat', 'controller': 'controleurs', 'paths': 'chemins lun',
    'power': 'alimentation electrique', 'supplies': 'alimentations', 'outlet': 'prise',
    'watts': 'puissance', 'input': 'entree', 'battery': 'batterie', 'ups': 'onduleur',
    'sitepower': 'site electrique', 'rack': 'baie', 'cooling': 'climatisation',
    'latency': 'latence delais', 'resolution': 'resolution dns', 'dns': 'resolveurs dns',
    'requests': 'requetes', 'request': 'requetes', 'blocked': 'refus regles',
    'loss': 'pertes', 'network': 'reseau', 'connections': 'connexions', 'connection': 'connexion',
    'session': 'sessions', 'backends': 'serveurs repartiteur', 'lb': 'repartiteur',
    'fc': 'fibre channel', 'share': 'partage', 'probe': 'sondes', 'protocol': 'nfs smb',
    'node': 'noeud', 'nasnode': 'nas noeud', 'sanvol': 'volume san', 'sanctrl': 'san controleurs',
    'sanfabric': 'san fibre', 'usable': 'utilisable', 'free': 'libre espace', 'array': 'baie',
    'replication': 'replication replique', 'replica': 'repliques', 'lag': 'retard file',
    'object': 'objet', 'bucket': 'compartiment objet', 'pool': 'pool',
    'redundancy': 'redondance', 'unschedulable': 'placement failedscheduling',
    'pods': 'conteneur', 'restart': 'terminaison redemarrage', 'pull': 'telechargement image',
    'error': 'erreurs', 'errors': 'erreurs', 'failure': 'echecs', 'memory': 'memoire',
    'eviction': 'evictions', 'consumer': 'consommation partition', 'consumers': 'consommateurs',
    'validity': 'validite certificat', 'backup': 'sauvegarde', 'jobs': 'travail',
}


def shortlist(wire):
    """Return texts only. Use metric words at higher weight, never a scenario-to-guide table."""
    docs = sorted(wire["choices"].values())
    if len(docs) != 59 or len(set(docs)) != 59:
        raise ValueError("unexpected guide catalog")
    measures, context = set(), set()
    for signal in wire["signals"].values():
        measures.update(tokens(signal.get("metric", "")))
        context.update(tokens(signal.get("message", "")))
    def expand(words):
        return words | {w for term in words for w in VOCAB.get(term, "").split()}
    main = expand(measures)
    extra = expand(context) - main
    words = [tokens(d.replace("œ", "oe")) for d in docs]
    frequency = Counter(w for terms in words for w in set(terms))
    query = grams(sorted(main | extra))
    def rank(i):
        matched = sorted(set(words[i]) & (main | extra))
        lexical = sum((2 if w in main else 1) * log(60 / (frequency[w]+1)) for w in matched)
        return (-round(lexical + cosine(query, grams(words[i])), 8), docs[i])
    return [docs[i] for i in sorted(range(len(docs)), key=rank)[:5]]
