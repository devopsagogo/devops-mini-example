# DevOps, by example

A mini DevOps example from BTO Intelligence: one small tested service,
one real infrastructure baseline kept as code, and a pipeline that
verifies both before anything deploys. It is the working companion to
[DevOps, Demonstrated](https://btoit.com/devops) and
[Infrastructure as Code, Demonstrated](https://btoit.com/infrastructure-as-code).

## The loop

```
code -> CI (tests + playbook syntax) -> deploy (apply the baseline) -> verify (probe the gate)
```

Every stage is in this repository:

| Stage | Where |
|---|---|
| Service | `service/status_check.py` - a stdlib-only HTTP health/status probe |
| Tests | `service/tests/` - unittest suite against a local fixture server |
| Baseline | `ansible/twin-baseline.yml` - a bench twin's baseline as an Ansible playbook |
| CI | `.github/workflows/ci.yml` - tests + playbook syntax check on every push |
| Deploy | `.github/workflows/deploy.yml` - manually triggered apply + verification |

## The service

`status_check.py` fetches a URL and reports the status code and the
security-relevant response headers as JSON, exiting non-zero when an
expectation fails:

```
python service/status_check.py https://example.com/ --expect-status 200
python service/status_check.py https://<gated-host>/ --expect-status 401 \
    --expect-header cache-control=no-store --expect-header www-authenticate=Basic
```

It is the pipeline's verification step: after the baseline applies,
the probe confirms the gate still refuses strangers and the baseline
headers are intact. Run its tests with:

```
python -m unittest discover -s service/tests -v
```

## The playbook

`ansible/twin-baseline.yml` is the **public edition** of the playbook
that runs a real private bench: directories and permissions, secrets
hygiene (presence and permissions only - contents are never read),
content-managed baseline files, and a closing live verification.

Every identifier is a variable; the committed copy carries only
placeholders. The running copy receives its real values from the
inventory and extra vars at apply time.

One deliberate omission: the gate file's contents are not managed or
published by this edition. Access-control internals are a disclosure
risk, so the play verifies the gate's presence, permissions and live
behaviour instead of printing its rules.

## The deploy

`deploy.yml` is manually triggered (`workflow_dispatch`) - a human
decides when the baseline applies. It installs a **dedicated,
revocable SSH key that exists for this demo alone**, applies the
playbook, and runs `status_check` against the gate. The key's public
half is the only thing on the server; removing that one line from the
server's `authorized_keys` retires the pipeline's access completely.

The job activates when the key and the bench coordinates are placed
in the repository's Actions secrets (the workflow lists them). In the
demonstration recorded on the BTO page, the apply step was executed
from BTO's own runner with this same playbook and the same dedicated
key, and the page says so - a stage is only ever credited with running
where it actually ran.

## Why this shape

A pipeline where it pays: changes are verified before they land, the
baseline is re-provable on demand, and the proof is a green run, not a
claim. Everything else about the environment this supports - one
operator, one server - stays with the panel and shell scripts that are
faster and cheaper there. Judgement per problem, not fashion.
