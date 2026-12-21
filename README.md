# Pourboire

Le client laisse un pourboire depuis son téléphone. Un prestataire de paiement simulé le confirme ou le refuse par webhook. Le gérant voit les pourboires, leur statut et la part de chacun.

## Lancer

```sh
DEMO=1 docker compose up --build
```

| Page | Adresse |
|---|---|
| Client | http://localhost:3000 |
| Gérant | http://localhost:3000/manager, identifiant `gerant`, mot de passe `pourboire` |

- **Carte de test** : « Acceptée » ou « Refusée ». Le résultat arrive 2 à 5 s plus tard.
- **Données de démo** : 90 jours, quatre personnes, deux équipes. L'IBAN de Chloé est refusé, David n'en a pas.
- **Repartir de zéro** : `docker compose down -v`.

### Sans `DEMO=1`

`DEMO=1` remplit les secrets manquants avec des valeurs de démo, publiques dans ce dépôt, et charge les données de démo. Sans lui, pas de données de démo, et un secret absent arrête l'application au démarrage. Ils vont dans un fichier `.env` :

| Variable | Rôle |
|---|---|
| `DJANGO_SECRET_KEY` | Signe les sessions |
| `DB_PASSWORD` | Mot de passe de PostgreSQL |
| `MANAGER_PASSWORD` | Mot de passe du compte `gerant`, créé au premier démarrage |
| `PSP_WEBHOOK_SECRET` | Signe les webhooks (HMAC), partagé avec le simulateur |
| `ENCRYPTION_KEY` | Chiffre les IBAN |

## Architecture

```mermaid
flowchart TD
    client["Client /"] --> web
    manager["Gérant /manager"] --> web
    client -- "carte -> jeton" --> psp
    web["web : Next.js :3000<br/>port ouvert"] -- "/api/* relayé" --> api
    api["api : Django"] -- HTTP --> psp
    psp["psp : simulateur<br/>:8011 ouvert pour /tokens"] -- "webhook signé (HMAC)" --> api
    reconciler["reconciler : toutes les 30 s"] -- "résultat manquant ?" --> psp
    api --> db[("db : PostgreSQL")]
    reconciler --> db
    psp --> sqlite[("SQLite")]
```

- **`web` ne fait qu'afficher.** Il relaie `/api` : une seule origine, pas de CORS.
- **`api` porte toutes les règles** : views > services > models.
- **`psp` ne partage ni code ni table avec `api`.** Ils ne se parlent qu'en HTTP.

Python 3.14, Django 6.1, PostgreSQL 18, Next.js 16, TypeScript.

## Choix principaux

### Argent

- **Des centimes entiers partout**, aucun float. Les euros saisis sont lus comme du texte : en JavaScript, `19.99 * 100` donne `1998.9999999999998`.
- **De 1 € à 500 €**, vérifié par le serveur et par la base.

### Paiement

- **Enregistrer, puis appeler le prestataire.** Le webhook trouve toujours le pourboire.
- **Le webhook décide** : `PENDING -> CONFIRMED | REFUSED`, puis définitif.

| Webhook reçu | Réponse |
|---|---|
| Signature invalide, ou plus de 5 min | 401 |
| Pourboire inconnu | 404 |
| Montant différent, paiement accepté | 422 |
| Valide, ou déjà traité | 200 |

- **Un webhook déjà reçu est ignoré** : chaque résultat porte un `event_id`, gardé en base avec le règlement.
- **Un rejeu est sans effet** : `UPDATE ... WHERE status = 'PENDING'`.
- **Le serveur crée l'ID du pourboire.** Le navigateur envoie un `Idempotency-Key` : même clé, un seul pourboire.
- **La carte va droit au prestataire**, qui rend un jeton. L'API ne voit que le jeton.
- **Le simulateur essaie 5 fois**, de 2 à 16 s d'écart.
- **Le simulateur perd 5 % des webhooks et en envoie 10 % deux fois**, exprès. Chaque pourboire n'est réglé qu'une fois. `PSP_FAILURE_RATE=0` et `PSP_DUPLICATE_RATE=0` dans `.env` les coupent.
- **Webhook perdu** : `reconciler` demande le résultat au prestataire.
- **Un historique par pourboire** : chaque appel au prestataire, webhook, doublon et rattrapage y est noté, pour le gérant.

### Répartition

- **Une journée va de 05:00 à 05:00.** Deux services, Matin et Soir, une cagnotte chacun.
- **Partage égal entre les présents du service.** Les centimes restants tournent chaque jour.

```
10,00 €, 3 présents  ->  3,34 / 3,33 / 3,33
10,00 €, 0 présent   ->  « 10,00 € non répartis », avec une alerte
```

- **Planifié veut dire présent.** Si quelqu'un ne vient pas, le gérant le décoche.
- **Les parts sont recalculées** à chaque chargement, jusqu'au versement du mois.

### Gérant

- **Toute route exige une connexion**, sauf celles du client, des webhooks, de la connexion et `/api/health`. Un test le vérifie.
- **Trois onglets** : Statistiques, Équipe (Membres, Planning), Versements. L'historique d'un pourboire s'ouvre depuis le tableau du jour.

### Versements mensuels

```
client --paiement--> compte du restaurant --virement mensuel--> IBAN de chacun
```

- **Un versement par personne et par mois**, garanti par la base.
- **Personne n'est payé deux fois** : un versement en attente repart avec la même référence.
- **Verser fige le mois.** Impossible tant qu'un pourboire est en attente.

## Écarté volontairement

- Vrai prestataire, remboursements, comptabilité.
- Plusieurs restaurants.
- Notifications, limitation de débit.

## Limites connues

- **Service déduit de l'heure du paiement** : un déjeuner payé à 17:05 va au soir.
- **Un mois versé ne se rouvre pas.**
- **IBAN chiffrés en base**, jamais renvoyés par l'API. Mais l'app détient la clé : un vrai prestataire les garderait.
- **Jetons** : ils n'expirent jamais et resservent.

## Avec deux jours de plus

**Un pourboire pour une équipe.** Le client choisit « Toute l'équipe », « Serveurs » ou « Cuisine » ; seuls les présents de cette équipe se le partagent. Si aucun n'est là, il reste non attribué, avec une alerte. Aujourd'hui, les équipes ne servent qu'à trier l'affichage.

**Plus de modalités de répartition**, par exemple par coefficient : 1,5 pour le chef principal, 1 pour un serveur. La cagnotte se partage au prorata des coefficients des présents.

**Un compte par membre** : il voit son solde et se le verse quand il veut. Il faut d'abord figer les parts chaque jour.

Ensuite : HTTPS, limitation de débit.

## Usage de l'IA

J'ai travaillé avec Claude Code, étape par étape : un plan, une étape à la fois, relue avant chaque commit.

**Où elle a aidé**

- Écrire le code et les tests de chaque étape.
- Chercher les cas limites : rejeu de webhook, double clic, prestataire injoignable, race-condition entre deux cartes.
- Vérifier les écrans dans Chrome, en taille téléphone et bureau.

**Ses limites**

- Elle a fait refuser par `reconcile` un pourboire inconnu du prestataire, sans la garde déjà en place pour les versements. Un client qui réessayait à ce moment était débité, et le pourboire restait refusé. Elle l'a noté comme limite connue au lieu de le corriger. Corrigé depuis.

## Tests

| | Tests | Lint |
|---|---|---|
| `api` | `DEMO=1 docker compose run --rm api python manage.py test` | `uv run ruff check` |
| `psp` | `uv run python -m unittest` | `uv run ruff check` |
| `web` | `npm test` | `npm run lint` |

**De bout en bout**, pile lancée avec `DEMO=1` : `npm run e2e` dans `web/`. Un téléphone paie avec la carte acceptée puis la refusée ; le gérant voit le pourboire. Chromium s'installe une fois avec `npx playwright install chromium`.
