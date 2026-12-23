# Run the demo page

The page shows the bundled corpus and nothing else. It needs no variable, volume, database, secret or
outgoing connection.

## Locally

```sh
python -m settlement_evidence.demo
```

`HOST` and `PORT` change the address. The default is `127.0.0.1:8080`.

## In a container

```sh
docker build -t settlement-conformance .
docker run --rm --read-only --cap-drop ALL -p 127.0.0.1:8080:8080 settlement-conformance
```

The container runs as a user without privileges, works with a read-only file system and stops within a
second. In the release test it used about 20 MB of memory when idle.

| Address | Content |
| --- | --- |
| `/`, `/ko` | The page in English and Korean |
| `/health` | `{"status":"ok","mode":"synthetic-only"}` |
| `/api/demo` | All expected reports |
| `/corpus/...` | The files listed in the manifest, the schemas and the reason codes |

Only `GET` and `HEAD` are answered. A query string gives 404.

## On Railway

Create one service from this repository. Railway builds it from the `Dockerfile`.

| Setting | Value |
| --- | --- |
| Health check path | `/health` |
| Health check timeout | 30 seconds |
| Variables | none. Railway sets `PORT` |
| Volume, database, cron | none |
| Replicas | 1 |

Set these in the service settings or in Railway's
[Infrastructure as Code](https://docs.railway.com/infrastructure-as-code). There is no `railway.json`
because Railway does not read it for new services.

Before you make a deployment public, check the spending limit of the workspace, look at `/` and `/ko`
once, and confirm that `/health` answers. Railway keeps its own request and runtime logs.
