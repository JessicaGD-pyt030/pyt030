READ ME FAIT AVEC IA A 100%


# SysWatch-API

Projet final PYT030 (sujet 3) : agent de supervision **système, processus et santé applicative**.
Chaîne complète : collecte (psutil / httpx) → stockage SQLite (WAL) → détection d'incidents → dashboard Grafana.

## Architecture

```
 psutil ─────────► collectors/system.py  ─┐
 psutil ─────────► collectors/process.py ─┤                      ┌─► Grafana
 httpx (asyncio) ► collectors/health.py  ─┤► main.py ► analyzer ─►│   (plugin
                                          │   (boucle 5 s)  │    │   frser-sqlite)
                                          └──────────────► database.py ─► SQLite (WAL)
```

| Module | Rôle |
|---|---|
| `config.py` | charge `config.yaml` vers des dataclasses typées |
| `models.py` | dataclasses des mesures |
| `collectors/system.py` | module A : CPU, load, iowait, RAM/swap, disques, débits I/O, IOPS |
| `collectors/process.py` | module B : processus surveillés (regex) + Top N CPU/RAM |
| `collectors/health.py` | module C : healthchecks HTTP asynchrones (code, TTFB, clé JSON, SSL) |
| `analyzer.py` | module D : seuils (disque, SSL, fuite mémoire) et anti-répétition |
| `database.py` | schéma, insertions paramétrées, purge, SLA |
| `logger.py` | console + fichier rotatif `app.log` |
| `main.py` | orchestration, arrêt propre SIGINT/SIGTERM |

### Modèle relationnel

| Table | Colonnes principales |
|---|---|
| `host_metrics` | id, timestamp, hostname, cpu_pct, load_1m/5m/15m, iowait_pct, cpu_per_core, ram_used_mb, ram_available_mb, ram_cache_mb, ram_pct, swap_pct, disk_read_mb_s, disk_write_mb_s, iops_read, iops_write |
| `disk_partitions` | id, timestamp, mountpoint, total_gb, used_gb, usage_pct |
| `process_metrics` | id, timestamp, pid, name, status, cpu_pct, rss_mb, num_threads, open_files, is_top, is_monitored |
| `service_health` | id, timestamp, service_name, url, status_code, response_time_ms, is_healthy, ssl_days_left, error_msg |
| `system_incidents` | id, timestamp, category, severity, resource_name, metric_value, threshold_value, description |

Chaque table a un index sur `timestamp` (composite avec `mountpoint`, `name` ou `service_name`).
Les tables sont indépendantes (séries temporelles) : pas de clés étrangères.

## Installation et lancement

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .                   # rend le package `syswatch` importable
python -m syswatch -c config.yaml  # --once pour un seul cycle
```

La base est créée dans `data/syswatch.db`. Arrêt propre avec Ctrl+C.

### Grafana

```bash
docker compose up -d
```

Ouvrir http://localhost:3000 (admin / admin). Datasource et dashboard sont provisionnés
automatiquement. Sans Docker : installer le plugin `frser-sqlite-datasource`, pointer sur
`data/syswatch.db`, importer `grafana/dashboard.json` (uid datasource : `syswatch-sqlite`).

Le dashboard a un rafraîchissement de 5 s, les variables `$service` et `$mountpoint`,
3 jauges + disque filtré, courbes CPU/Load et I/O, tableau des processus, state timeline des
services, temps de réponse, jours SSL restants, SLA global et tableau des incidents.

### Tests et qualité

```bash
pytest
ruff check src tests
```

## Choix techniques

- **WAL** : Grafana lit pendant que Python écrit, sans `database is locked`.
- **Requêtes paramétrées** partout ; les noms de tables viennent de constantes.
- **Dataclasses + type hints** : modèle explicite, insertions génériques via `astuple`.
- **asyncio + httpx** : tous les services sont testés en parallèle ; le SSL tourne dans un thread
  (`asyncio.to_thread`) en parallèle de la requête HTTP et est mis en cache 1 h.
- **TTFB** : mesuré à la réception des en-têtes (`client.stream`).
- **Débits** : `compute_rate` renvoie `None` si Δt invalide ou compteur remis à zéro.
- **Fuite mémoire** : RSS strictement croissant sur N relevés (`deque(maxlen=N)`).
- **Cooldown** : un même incident n'est pas re-journalisé avant `cooldown_seconds`.
- **`Event.wait()`** au lieu de `sleep()` : arrêt immédiat sur signal.
- Un cycle en erreur est loggué et n'arrête pas l'agent.

## Limites

- SQLite : un seul écrivain à la fois (suffisant ici).
- `asyncio.run` crée une boucle et un client HTTP à chaque cycle.
- `cpu_percent` vaut 0 au premier cycle ; débits disque `None` au premier cycle.
- `iowait`, cache RAM et descripteurs de fichiers dépendent de l'OS (Linux surtout).
- Pas de notification externe (mail, Slack) : alertes visibles dans Grafana et les logs.
