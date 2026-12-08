# chill&flix — ALPHA TEST

**Version 0.1.0-alpha.3 · Serveur et application de bureau sous Linux**

Une vidéothèque privée pour retrouver ses films, séries et animés. Tu peux les lire dans le navigateur sur le réseau local, ou dans VLC avec l’application de bureau.

> Version de test : l’interface et les réglages peuvent évoluer. Aucun film, sous-titre ou catalogue personnel n’est fourni.

## Application de bureau

- Trois sections : **Films**, **Séries**, **Animé**.
- Import de dossiers et sous-dossiers, nettoyage des noms et détection des doublons.
- Recherche, tri, favoris et modification des titres et catégories.
- Lecture locale avec VLC ; association de sous-titres SRT, ASS, SSA et VTT.
- Choix de sortie audio, HDMI automatique si une TV est branchée, sinon sortie système.
- Son original par défaut, volume initial de 85 %, limite d’amplification à 100 %.
- Compression des écarts voix/effets facultative, désactivée par défaut.
- Raccourcis dans le menu des applications et sur le bureau.

Les fichiers vidéo restent à leur emplacement. Retirer un titre de la bibliothèque ne supprime pas sa vidéo.

## Installation de l’application de bureau

Cloner le dépôt ou télécharger l’archive de la branche `main`, puis ouvrir un terminal dans le dossier obtenu. Pour utiliser uniquement le lecteur web, suivre la section **Serveur vidéo sur le réseau local**.

Prérequis : Python 3.10+, PyGObject, GTK 3, Flatpak, VLC via Flathub et `pactl` (PulseAudio ou compatibilité PipeWire).

### Arch Linux / CachyOS

```sh
sudo pacman -S --needed python python-gobject gtk3 flatpak libpulse xdg-user-dirs
```

### Debian / Ubuntu

```sh
sudo apt install python3 python3-gi gir1.2-gtk-3.0 flatpak pulseaudio-utils xdg-user-dirs
```

### VLC et installation de chill&flix

```sh
flatpak --user remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak --user install flathub org.videolan.VLC
python3 install.py
```

L’installateur vérifie les dépendances puis installe l’application pour le compte courant, sans privilèges administrateur. Il n’installe pas les dépendances automatiquement.

Pour vérifier les dépendances sans installer :

```sh
python3 install.py --check
```

Pour lancer depuis le dossier source :

```sh
python3 cinema.py
```

## Serveur vidéo sur le réseau local

Le serveur web fonctionne avec Python 3.10+ sous Linux. **Films & séries** rassemble les vidéos du dossier du serveur et des disques USB détectés. Les onglets **Films**, **Séries** et **Animés** filtrent cette bibliothèque.

```sh
mkdir -p "$HOME/Films"
python3 server.py --media "$HOME/Films"
```

Ouvre `http://127.0.0.1:8765` pour essayer sur le même ordinateur. Pour un autre appareil du réseau local, définis `CHILLFLIX_PASSWORD` et ajoute `--host 0.0.0.0`. Ouvre ensuite `http://IP-DU-SERVEUR:8765` avec le compte `chillflix`. Le serveur utilise HTTP, à réserver à un réseau privé de confiance. Pour un accès distant, place-le derrière un VPN ou un service HTTPS.

### Interface et fiches

Le bouton **+** transfère des fichiers vers le dossier principal du serveur. L’ajout peut classer un épisode à partir du nom du fichier ou garder la catégorie sélectionnée. Les fichiers de même nom dans la même catégorie ne sont pas remplacés. Le thème noir et rose **Cwute**, dans **Paramètres → Spécial**, ajoute une mascotte dessinée en SVG et des émoticônes animées. Chaque thème dispose de son propre fond illustré, visible derrière la vidéothèque. Les préférences de thème et d’animation restent dans le navigateur.

À l’ouverture d’une fiche, le titre est détecté à partir du fichier. Les métadonnées locales sont prioritaires : `Titre.nfo`, `Titre-poster.jpg` et `Titre-fanart.jpg` à côté de la vidéo. Si FFmpeg est disponible sur le serveur, une image extraite de la vidéo sert de vignette. Les résumés et les affiches TVmaze peuvent compléter les fiches de séries et d’animés. Configure `CHILLFLIX_TMDB_TOKEN` (jeton de lecture API TMDB) dans l’environnement du serveur pour aussi chercher les films et enrichir les fonds. Les suggestions externes peuvent être désactivées dans **Paramètres**.

### Profils et statistiques

Au lancement, choisis un profil ou crée-le avec **+**. Le nom, le genre préféré, l’avatar et les stats sont enregistrés sur le serveur, et suivent le profil d’un appareil à l’autre. Ce sont des profils de la bibliothèque partagée, accessibles aux personnes qui connaissent le mot de passe du serveur.

**Stats** montre les 7 ou 30 derniers jours ou les 12 derniers mois. Le temps est compté pendant la lecture dans le navigateur, sans compter les pauses ou les sauts, à partir de cette version. Le temps de lecture VLC n’est pas suivi. La base SQLite est créée dans le dossier `--media` par défaut. Utilise `--state-dir` pour la placer dans un autre dossier inscriptible.

### Disques externes

Le serveur détecte les disques USB montés sous `/run/media`, `/media`, `/mnt` ou `/srv`. Les vidéos apparaissent automatiquement après le montage et disparaissent après le retrait. Aucune copie des vidéos n’est créée. Tu peux utiliser `Films`, `Séries` et `Animés` à n’importe quel niveau du disque pour activer les filtres. À défaut, un nom comme `S01E03` est classé en série.

`--auto-mount` tente de monter les nouveaux disques en lecture seule avec UDisks. Le montage dépend des droits du compte Linux. Pour un serveur sans session graphique, configure sinon le montage par UUID dans Linux sous `/mnt` ou `/srv`. L’option `--no-usb` limite le catalogue au seul dossier indiqué. La clé de récupération étiquetée `WINUSB` est ignorée.

MP4 (H.264/AAC) et WebM sont conseillés. MKV, MOV et les autres formats dépendent de l’appareil. Le serveur ne transcode pas. Le client GTK et VLC restent disponibles pour la lecture locale avec sous-titres externes.

## Utilisation de l’application de bureau

1. Choisir Films, Séries ou Animé.
2. Cliquer sur **+ Dossier vidéo** et sélectionner le dossier et sa catégorie.
3. Cliquer sur **Lire la vidéo** pour ouvrir VLC.
4. Utiliser **Sous-titres…** sur une carte pour associer un fichier externe, puis relancer la vidéo.

Les sous-titres voisins du fichier vidéo sont détectés automatiquement lorsqu’ils portent le même nom, avec éventuellement un suffixe de langue, par exemple `Mon film.fr.srt`. Une piste française est préférée lorsqu’elle existe. Les pistes intégrées restent accessibles depuis le menu Sous-titres de VLC.

Dans VLC : Espace = pause ; F = plein écran ; Échap = quitter le plein écran ; V = changer de piste de sous-titres.

### Son / HDMI

La sortie et le volume peuvent être modifiés pendant une lecture lancée depuis l’application. Le profil sonore et le décalage prennent effet à la prochaine lecture. Le volume matériel de la TV ou du casque reste indépendant.

Le mode automatique choisit une sortie HDMI détectée comme branchée. Sans HDMI disponible, il suit la sortie système. Le son original est recommandé pour commencer ; le profil Dialogues clairs est facultatif. La limite à 100 % évite la suramplification logicielle mais ne garantit pas l’absence de défaut dans le fichier source ou le matériel.

## Données de l’application de bureau

- Application installée : `${XDG_DATA_HOME:-~/.local/share}/chill-flix/app`.
- Bibliothèque et préférences : `${XDG_DATA_HOME:-~/.local/share}/chill-flix`.
- La bibliothèque commence vide et n’est pas synchronisée avec un service externe.

## Limites de l’application de bureau

- Testée sur CachyOS avec PipeWire/PulseAudio et VLC Flatpak.
- Aucun support Windows ou macOS dans cette version.
- Import manuel des nouveaux fichiers, pas de surveillance automatique des dossiers.
- Pas de regroupement automatique des saisons ni de téléchargement de sous-titres.
- La synchronisation des sous-titres dépend du fichier choisi et de la version vidéo.
- Un disque débranché ou un fichier déplacé peut nécessiter un nouvel import.
- Les réglages audio peuvent nécessiter des ajustements selon la TV ou le casque.

## Signaler un problème

Ouvrir une issue avec la distribution Linux, la version de VLC, les étapes pour reproduire le problème et le résultat attendu. Éviter d’inclure sa bibliothèque ou des chemins personnels dans les captures et les journaux.

## Vérifications de développement

```sh
python3 -m unittest discover -s tests -v
python3 -m py_compile cinema.py player.py audio_settings.py install.py server.py library.py metadata.py library_extras.py
```
