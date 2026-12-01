# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 STP Dashboard authors. This program comes with ABSOLUTELY NO WARRANTY; see LICENSE.
# Disposition du theme STP HUD (480x320), partagee par make_background.py et rappelee dans theme.yaml.
# Version "grandes colonnes" : CPU a gauche, GPU a droite, colonne date/heure au centre (texte droit
# empile), logo STP + son orbe en transparence derriere.

# logo en fond, centre, presque a la taille de l'ecran
LOGO_W = 336
LOGO_CENTER = (240, 160)
LOGO_ALPHA = 0.38

CPU_PANEL = (4, 4, 208, 316)     # x0, y0, x1, y1
GPU_PANEL = (272, 4, 476, 316)
TITLE_Y = 18                     # ligne du titre CPU / GPU

GAUGE_R = 68                     # compteur d'utilisation (270 degres)
GAUGE_PAD = 20                   # marge autour de l'arc (graduations, liseré rouge)
CPU_GAUGE = (106, 114)
GPU_GAUGE = (374, 114)
GAUGE_A0, GAUGE_A1 = 135, 405    # debut / fin de l'arc (degres, 0 = droite, sens horaire)

ORB_R = 34                       # orbe de temperature
CPU_ORB = (106, 256)
GPU_ORB = (374, 256)
SEP_Y = 199                      # filet entre compteur et orbe

TIME_STRIP = (214, 4, 266, 316)  # colonne date / heure, au centre entre CPU et GPU
TIME_SPLIT_Y = 150               # separation date (en haut) / heure (en bas)
