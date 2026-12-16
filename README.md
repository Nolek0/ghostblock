# Ghostblock : bloqueur de pubs furtif (Chrome, MV3)

## Installer (2 minutes)
1. Télécharge **[ghostblock.zip](https://github.com/Nolek0/ghostblock/releases/latest/download/ghostblock.zip)**
   et dézippe-le (double-clic). Range le dossier `ghostblock` là où il restera (Documents par exemple) :
   Chrome le relit à chaque démarrage, il ne faut pas le supprimer.
2. Ouvre `chrome://extensions` (copie-colle dans la barre d'adresse)
3. Active **Mode développeur** (en haut à droite)
4. **Charger l'extension non empaquetée** → choisis le dossier `ghostblock`
5. Épingle l'icône : pièce de puzzle en haut à droite → punaise à côté de Ghostblock

Mise à jour : retélécharge le zip, remplace le dossier, puis ↻ sur Ghostblock dans `chrome://extensions`.
Depuis le code source : pareil, avec le dossier `ext/` du dépôt.

## Utiliser (clic gauche sur l'icône)
- **Protection** : interrupteur général. En pause, plus rien n'est bloqué nulle part et l'icône devient grise.
- **Actif sur ce site** : met Ghostblock en pause sur le site ouvert seulement (icône grise sur ses onglets).
  Utile si un site casse ou refuse de s'afficher.
- **Compteurs** : pubs bloquées sur la page, onglets pub fermés dans l'onglet, et le total depuis l'installation.
- **Options** : fermeture des pop-ups / redirections pub, YouTube (pubs coupées et masquées), compteur sur l'icône.
- Après un changement, le bouton **Recharger** applique tout de suite à la page ouverte.

Les réglages sont dans `chrome.storage.local` ; `background.js` les applique (règles réseau activées ou non,
règle « tout autoriser » pour les sites en pause, scripts YouTube / iframes pub enregistrés ou retirés).

## Principe (pourquoi c'est furtif)
- **Sites normaux : zéro JavaScript injecté.** Les bibliothèques pub (adsbygoogle, GPT, apstag…) se chargent
  normalement, donc le site voit exactement les mêmes globals, iframes et réponses réseau.
  Seul le **contenu des iframes pub** (cross-origin, illisible par le site) est rendu invisible (`adframe.css`),
  et les images/vidéos des régies sont neutralisées. Pour le site, ça ressemble à un emplacement pub non rempli.
  Le cadre caché prend le thème clair/sombre du site (lu dans un monde isolé, invisible pour la page) : sinon
  Chrome dessine un rectangle blanc derrière une pub claire sur un site sombre. Test visuel : `test/darkframe.html`.
- **Pubs dessinées dans la page** (pas dans une iframe) par les bibliothèques qu'on laisse tourner : barre ancre et
  vignette AdSense, puces pub dans le texte (`google-anno`), interstitiels et lecteurs vidéo GPT (Voltax/STN),
  barre collante Snigel. Liste `GENERIC_HIDE` de `background.js`, en `opacity:0` + clics désactivés, sur tous les
  sites. Les formats plein écran laissent passer les clics (sinon la page serait bloquée par une pub invisible).
- **Widgets natifs (Taboola, Outbrain, MGID…)** : le loader tourne, les serveurs de contenu sont coupés.
- **Toutes les autres régies** : ~50 000 domaines pub tirés d'EasyList + uBlock filters, les extensions de domaine
  jetables (`.cfd`, `.sbs`, `.cyou`…) et les formes d'URL des régies qui changent de domaine tous les jours
  (Adsterra, popunders, push). **Leurs scripts tournent normalement**, sur tous les sites : un site vérifie que sa
  régie et son anti-adblock se sont chargés (Aternos → Snigel `adngin`, Ad-Shield sur `html-load.com`), et un
  script remplacé par un no-op se voit tout de suite. Seul ce qu'elles affichent est neutralisé : iframes → page
  vide (cross-origin, le site ne peut pas regarder dedans), images → gif 1×1, vidéos coupées. Rien de ce que la
  page peut voir échouer (script, fetch/XHR, websocket) n'est bloqué. Les pop-ups qu'elles ouvrent sont fermés
  par `background.js` (ci-dessous).
- **Règles cosmétiques par site** (≈8 500 sites, ex. `nxbrew.net##.code-block`) : feuille de style utilisateur en
  `opacity:0` + clics désactivés, sans toucher aux dimensions (les tests d'appâts ne voient rien).
- **Popunders / tab-unders / redirections forcées** (`background.js` + `clicks.js`) : les clics sont suivis dans un
  monde isolé (invisible pour la page). Un nouvel onglet est fermé s'il ne correspond pas au lien cliqué
  (popunder sur un lien, sur du texte, sans clic). Tab-under : l'onglet copie est fermé et l'onglet d'origine va
  là où tu as cliqué. Redirection forcée vers une régie : bloquée, la page d'origine est remise.
  Les vrais liens `target=_blank` et les popups de connexion (OAuth) passent, y compris quand le site fait passer
  le lien par sa propre redirection (Gmail → `google.com/url?q=…`, Facebook → `l.facebook.com`…).
  Jamais de page Chrome « bloqué par une extension » qui reste à l'écran : un onglet qui n'existe que pour la
  pub (faux bouton « Télécharger », popup, page relais) est fermé ; un onglet où tu étais revient sur sa page.
  Site en pause ou option pop-ups coupée : les pages pub ne sont plus bloquées du tout (elles s'ouvrent normalement).
- **YouTube** (`yt-skip.js` + `yt.css`) : YouTube impose désormais la durée de la pub côté serveur. Si on retire
  la pub des données du lecteur (ou qu'on l'accélère), la vidéo reste sur un **écran noir** aussi longtemps que la
  pub, et YouTube affiche « La lecture de votre vidéo se bloque ? » (= bloqueur détecté). Mesuré dans `yt_play.py`.
  Donc la pub joue normalement (rien n'est bloqué sur les pages YouTube, ni ses pings), mais **coupée et invisible**.
  Le bouton « Passer » reste visible : YouTube ignore les clics simulés, il faut cliquer soi-même.
  Les encarts pub de l'interface (accueil, recherche, à droite) sont masqués. Avec YouTube Premium : aucune pub du tout.

## Tests (`test/`)
- `run.py` : même page de détection (≈60 sondes : appâts CSS, chargement de scripts pub, fetch/XHR/img/iframe,
  intégrité des fonctions natives, cross-realm, stack traces, `prepareStackTrace`, globals, DOM, sonde de l'ID
  d'extension…) lancée dans Chromium **sans** puis **avec** l'extension. Toute différence = fuite.
  Un 2e run propre sépare le bruit (timing réseau) des vraies fuites.
- `frames_check.py` : vérifie que le contenu des iframes pub est bien invisible.
- `yt_play.py` : vrai YouTube, délai avant que la vraie vidéo démarre, pub affichée, attente après la pub.
  En Chrome headless, **n'importe quelle** extension chargée (même vide) fait rejeter les flux vidéo par la
  protection anti-robots de YouTube (403) : on injecte donc les scripts de Ghostblock (`INJECT=…`) au lieu de
  charger l'extension. `FRESH=1` = un navigateur neuf par vidéo (YouTube limite les pubs par session).
- `regex_check.py` : demande à Chrome (`isRegexSupported`) si chaque règle regex tient dans sa limite de 2 Ko.
  Chrome ignore les règles trop grosses (erreur « regexFilter value exceeded the 2KB memory limit »).
- `rules_match.py` : demande au moteur de règles de Chrome (`testMatchOutcome`) quelle règle se déclenche sur des
  URL de pub typiques, et vérifie que des URL normales (jQuery, reCAPTCHA, Cloudflare, YouTube…) passent.
- `popup_test.py` : captures de la fenêtre (sombre / clair / site en pause / protection en pause) et vérifie que
  chaque interrupteur change vraiment ce que fait l'extension (règles, scripts, pubs neutralisées au rechargement).
  Ouvre aussi la fenêtre comme un vrai clic sur l'icône pour lire le compteur de la page.
- `pop_test.py` : 14 scénarios (popunder sur lien, popunder sur texte, tab-under, redirection forcée vers `.cfd`,
  lien `target=_blank` légitime, popup de connexion légitime, lien façon Gmail passant par une redirection,
  faux bouton « Télécharger » vers un domaine pub listé (nouvel onglet, même onglet, 2 clics), popup direct ou via
  page relais, site ouvert par toi qui renvoie vers une pub), sans/avec extension. Le domaine pub (werefilledwit.org)
  pointe vers le serveur de test local : jamais contacté. `TRACE=0.1` affiche les onglets toutes les 0,1 s. Pilote Chrome en CDP brut
  (Playwright se bloque avec le service worker de l'extension). Il faut `pip install websocket-client`.

Pour relancer (il faut Playwright : `pip install playwright && python -m playwright install chromium`) :
```
python test/run.py
FRESH=1 INJECT=iso:ext/yt-skip.js python test/yt_play.py clean kJQP7kiw5Fk JGwWNGJdvx8
python test/pop_test.py
python test/popup_test.py
python test/regex_check.py
python test/rules_match.py
```
`gen_rules.py` régénère `ext/rules.json`, `ext/data/` (domaines + règles cosmétiques) et la section `adframe.css`
du manifest, à partir de `lists/easylist.txt` et `lists/ubo_filters.txt`.

## Crédits
Listes de filtres : [EasyList](https://easylist.to/) (GPLv3 / CC BY-SA 3.0) et
[uBlock filters](https://github.com/uBlockOrigin/uAssets) (GPLv3). `lists/` en contient une copie ;
`ext/rules.json` et `ext/data/` en sont générés par `gen_rules.py`.
