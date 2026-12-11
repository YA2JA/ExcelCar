"""Outils de pilotage d'un cobot UR3e (URScript) depuis le PC.

Le paquet fournit :
- un client TCP (URScript port 30002 + Dashboard Server port 29999) ;
- un sous-programme « compteur » qui barre chaque chiffre d'un nombre ;
- des utilitaires de paramétrage (apprentissage des coins, grille, outil, trait).

L'adresse IP du cobot est lue dans la variable d'environnement ``cobot_ip``
(``COBOT_IP`` en secours), surchargable via l'option ``--ip``.
"""

__version__ = "0.1.0"
