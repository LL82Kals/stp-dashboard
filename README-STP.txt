STP DASHBOARD 1.0.0-beta.2
==========================
Affichage de l'etat de votre PC sur un ecran USB Turing Smart Screen 3,5" (revision A, USB 1A86:5722).

Utilisation : lancez « STP Dashboard » (Bureau ou menu Demarrer), choisissez une configuration puis « Appliquer a l'ecran ».
L'icone pres de l'horloge permet de rouvrir les reglages ou de quitter. L'ecran est detecte automatiquement.

Si l'ecran est absent : un message s'affiche pres de l'horloge ; branchez-le, tout reprend tout seul.
Temperature du processeur : rien a faire. L'installeur (qui demande une seule fois l'autorisation administrateur)
installe le lecteur de capteurs et cree la tache « STP Dashboard Capteurs » ; le programme s'utilise ensuite avec un
compte ordinaire. Si une mesure est illisible sur votre PC, « N/D » s'affiche (diagnostic : menu Demarrer,
« STP Dashboard - Diagnostic capteurs »).
Reglages et journal : %LOCALAPPDATA%\STP Dashboard (config.yaml, log.log).

Windows 10 (1809) ou 11, 64 bits. Aucune autre installation n'est necessaire.
Si Windows SmartScreen affiche « Windows a protege votre PC » : « Informations complementaires » puis « Executer quand meme »
(le programme n'est pas encore signe numeriquement).

Logiciel libre sous licence GNU GPL v3 ou ulterieure, SANS AUCUNE GARANTIE : voir LICENSE.
Composants tiers : THIRD-PARTY.txt. Code source complet : dossier « Source » et https://github.com/LL82Kals/stp-dashboard Aucun accord de confidentialite n'est demande ;
vous pouvez copier, modifier et redistribuer ce logiciel selon les termes de la GPL.
