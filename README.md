# Swarm Task Manager – Docker Swarm projektfeladat

Egyszerű feladatkezelő webalkalmazás, amely **három különböző, együttműködő Docker Swarm szolgáltatásból** áll.
A felhasználó feladatokat hozhat létre, listázhat, késznek jelölhet és törölhet; az adatok PostgreSQL-ben tárolódnak.

**Nyilvános URL:** `https://<aktuális>.trycloudflare.com` *(a bemutató előtt frissítendő – lásd 6. pont)*

## 1. Architektúra

```mermaid
flowchart LR
    U[Böngésző / mobil] -->|HTTPS| CF[Cloudflare Quick Tunnel]
    CF -->|http://localhost:8080| ING((Swarm ingress<br/>:8080))
    subgraph Swarm["Docker Swarm stack: projekt"]
      direction LR
      subgraph FE["overlay: frontend"]
        W1[web #1<br/>nginx]
        W2[web #2<br/>nginx]
        A1[api #1<br/>FastAPI]
        A2[api #2<br/>FastAPI]
      end
      subgraph BE["overlay: backend (internal)"]
        DB[(db<br/>PostgreSQL 16)]
      end
      ING --> W1 & W2
      W1 & W2 -->|/api/* → http://api:8000| A1 & A2
      A1 & A2 -->|db:5432| DB
      DB --- V[(volume: db-data)]
      S{{secret: db_password}} -.-> A1 & A2 & DB
    end
```

| Service | Image | Replikák | Szerep |
|---|---|---|---|
| `web` | `ggpotatoe/swarm-taskmanager-web:1.0.0` (saját) | 2 | Statikus felület + reverse proxy; **egyetlen publikált port (8080)** |
| `api` | `ggpotatoe/swarm-taskmanager-api:1.0.0` (saját) | 2 | FastAPI REST API, üzleti logika, állapotmentes |
| `db` | `postgres:16.6-alpine` | 1 | Tartós adattárolás, named volume `db-data` |

**Hálózat és biztonság**
- A szolgáltatások **név alapján** érik el egymást a Swarm beépített DNS-én keresztül (`api`, `db`).
- Két overlay hálózat: `frontend` (web ↔ api) és `backend` (api ↔ db, `internal: true`). A `web` nem éri el közvetlenül az adatbázist, a `db` nincs publikálva.
- Az adatbázis jelszava **Docker secret** (`db_password`), a konténerekben a `/run/secrets/db_password` fájlban jelenik meg (`POSTGRES_PASSWORD_FILE`, `DB_PASSWORD_FILE`). A repository nem tartalmaz jelszót.
- Az API nem root felhasználóval fut, minden szolgáltatásnak van erőforráskorlátja.
- Minden image-verzió rögzített (nincs `latest`).

**Megbízhatóság**
- `healthcheck` mindhárom szolgáltatáson (`/healthz`, `/health` + DB ping, `pg_isready`).
- `restart_policy: condition: any`, rolling update (`start-first`, hiba esetén `rollback`).
- Az API induláskor újrapróbálkozik, amíg az adatbázis el nem érhető.

## 2. Könyvtárszerkezet

```
api/            FastAPI alkalmazás + Dockerfile
web/            nginx config, statikus HTML + Dockerfile
stack.yml       Swarm stackfájl
scripts/test.ps1  automatikus tesztek, kimenet: evidence/
secrets/        (git-ignored) helyi titkok
```

## 3. Előfeltételek
- Docker Engine / Docker Desktop 24+ (tesztelve: 28.5.1), Swarm mód
- Docker Hub fiók (`ggpotatoe`)
- `cloudflared` a nyilvános eléréshez

## 4. Build és push

```powershell
docker build -t ggpotatoe/swarm-taskmanager-api:1.0.0 ./api
docker build -t ggpotatoe/swarm-taskmanager-web:1.0.0 ./web
docker login
docker push ggpotatoe/swarm-taskmanager-api:1.0.0
docker push ggpotatoe/swarm-taskmanager-web:1.0.0
```

## 5. Telepítés (manager node-on)

```powershell
docker swarm init
docker node ls

# erős, véletlen jelszó secretként - nem kerül fájlba
$b = New-Object byte[] 24; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
([Convert]::ToBase64String($b) -replace '[+/=]','') | docker secret create db_password -

docker stack deploy -c stack.yml projekt
docker stack services projekt
docker stack ps projekt
```

Az alkalmazás: <http://localhost:8080>

Leállítás: `docker stack rm projekt` (a `projekt_db-data` volume megmarad).

## 6. Nyilvános elérés (Cloudflare Quick Tunnel)

```powershell
winget install --id Cloudflare.cloudflared
cloudflared tunnel --url http://localhost:8080
```

A kiírt `https://….trycloudflare.com` URL ideiglenes, a gépnek és a tunnelnek futnia kell a bemutató alatt. A bemutató után a tunnelt le kell állítani (Ctrl+C).

## 7. Tesztek

Automatikusan: `powershell -ExecutionPolicy Bypass -File scripts\test.ps1` – a kimenet az `evidence/` mappába kerül.

| Teszt | Lépés | Elvárt eredmény |
|---|---|---|
| Funkcionális | feladat létrehozása (UI vagy `POST /api/tasks`), majd visszaolvasás | a feladat megjelenik a listában |
| Terheléselosztás | többszöri `GET /api/info` | a válaszok több api replikától érkeznek |
| Skálázás | `docker service scale projekt_api=3` | `docker service ps projekt_api` → 3/3 Running |
| Hibatűrés | `docker rm -f <api konténer>` | Swarm új taskot indít, újra 3/3 (régi: `Failed … exit 137`) |
| Perzisztencia | `docker service update --force projekt_db` | új db konténer, az adatok megmaradtak |
| Külső elérés | nyilvános URL megnyitása mobilneten | az alkalmazás működik |

Az utolsó helyi futás eredménye: **minden teszt sikeres** (lásd `evidence/test-*.log`).

## 8. Ismert korlátozások
- Egy node-os Swarm (Docker Desktop): a hibatűrés task-szintű, nem node-szintű.
- Az adatbázis egy replikás, `local` volume-mal – több node esetén a `node.role == manager` constraint tartja ugyanazon a node-on.
- A TryCloudflare URL ideiglenes, minden indításkor változik; nincs SLA.
- Nincs felhasználókezelés/autentikáció (demó alkalmazás, csak tesztadatok).
