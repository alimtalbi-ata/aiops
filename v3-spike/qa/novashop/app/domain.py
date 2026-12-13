PRODUCTS = [
 (1,'Casque Nova','Audio',7990, '🎧'),(2,'Clavier Atlas','Informatique',6490,'⌨️'),
 (3,'Écran Horizon','Informatique',24990,'🖥️'),(4,'Montre Pulse','Connecté',12990,'⌚'),
 (5,'Enceinte Echo','Audio',4990,'🔊'),(6,'Souris Orbit','Informatique',3490,'🖱️'),
 (7,'Caméra Focus','Connecté',8990,'📷'),(8,'Station Charge','Accessoires',2990,'🔋')]

def normalize_items(items):
    if not isinstance(items,list) or not 1 <= len(items) <= 30:
        raise ValueError('Panier invalide')
    result={}
    for item in items:
        if not isinstance(item,dict): raise ValueError('Article invalide')
        pid,qty=item.get('id'),item.get('qty')
        if type(pid) is not int or type(qty) is not int or pid<1 or not 1<=qty<=20:
            raise ValueError('Article ou quantité invalide')
        result[pid]=result.get(pid,0)+qty
        if result[pid]>20: raise ValueError('Quantité maximale dépassée')
    return sorted(result.items())
