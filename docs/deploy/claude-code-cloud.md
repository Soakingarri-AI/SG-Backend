# Claude Code in the cloud (claude.ai/code)

Run SoakinGarri work in Anthropic-hosted sessions instead of on the dev
machine: the VM keeps working after the laptop is closed, and each task ends
on its own GitHub branch. This is the setup runbook.

The repositories involved:

| Repo | Owner | Contents |
|---|---|---|
| `Soakingarri-AI/SG-Backend` | org `Soakingarri-AI` | this repo — API, web, rag_collector, infra, docs |
| `soakingarri/Soakingarri` | account `soakingarri` | the Ask RAG building blocks (retrieval, reranker, keyword index, eval) |

## 1. Account and sign-in

1. The claude.ai account needs a **Pro, Max, Ultra or Team** plan. Cloud
   sessions are not available on Zero Data Retention, the HIPAA configuration
   or with customer-managed keys.
2. Open **https://claude.ai/code** and sign in. The same sessions are reachable
   from the Claude mobile app's **Code** tab, from the desktop app with
   **Cloud** selected, and from this terminal with `claude --cloud`.

## 2. Give it GitHub access

1. Install the Claude GitHub App: **https://github.com/apps/claude/installations/new**.
2. Install it **twice** — once on the `Soakingarri-AI` organization and once on
   the `soakingarri` account — and grant it the two repositories above. An
   organization owner has to approve the installation on `Soakingarri-AI`.
3. Back on claude.ai/code the repositories appear in the picker. If they don't,
   the installation's repository access doesn't include them yet.
4. Terminal alternative: `gh auth login`, then `/web-setup` inside Claude Code.
   That uploads the `gh` token instead of using the App. The App is the better
   option here because the token route stores a long-lived GitHub credential.
5. To revoke later: claude.ai/customize/connectors, or uninstall the App.

## 3. Create the environment

On the claude.ai/code start screen, open the environment selector (first
control under the message box) -> **New environment**. Name it `SG-Backend`.

**Network access** — leave it on **Limited** with **Allow package managers**
checked. The default allowlist already covers `*.amazonaws.com` (Bedrock, S3,
STS), `github.com`, PyPI, npm and the Ubuntu archives. Add these lines to
**Allowed domains** so sessions can reach our own services:

```
api.soakingarri.com
*.soakingarri.com
```

**Setup script** — upload [`infra/claude-cloud/setup.sh`](../../infra/claude-cloud/setup.sh).
It installs PostgreSQL 16 + pgvector, Redis, the AWS CLI v2 and creates the
`soakingarri` role/database, so the test suite runs without Docker. It runs as
root on Ubuntu 24.04 before Claude Code starts, must exit 0, and has roughly a
five-minute budget before the filesystem snapshot is taken. It re-runs when the
script changes or the ~7-day cache expires.

**Environment variables** — see the next section.

## 4. AWS credentials

Cloud sessions can't use the laptop's `~/.aws` profile and can't assume a role
without base credentials, so they need an access key for an IAM user created
for this purpose only. Do **not** reuse the `claude-code` user's key: that one
carries `ec2:*` and role-creation rights, and it already exists on the laptop.

The `claude-code` user cannot create IAM users, so this part is done once by an
account administrator in the console (or with an admin profile):

```bash
aws iam create-policy \
  --policy-name soakingarri-cloud-agent \
  --policy-document file://infra/claude-cloud/cloud-agent-policy.json

aws iam create-user --user-name soakingarri-cloud-agent
aws iam attach-user-policy --user-name soakingarri-cloud-agent \
  --policy-arn arn:aws:iam::431856071890:policy/soakingarri-cloud-agent

aws iam create-access-key --user-name soakingarri-cloud-agent
```

[`cloud-agent-policy.json`](../../infra/claude-cloud/cloud-agent-policy.json)
allows Bedrock model invocation and Knowledge Base retrieval, read/write on the
`soakingarri-*` buckets, read-only S3 Vectors, EC2/CloudWatch describe, and
explicitly denies everything under `iam`, `organizations` and billing. It does
not allow EC2 or S3 Vectors deletion — those stay manual.

Paste the key into the environment's **Environment variables** box, `.env`
style, one per line:

```
AWS_ACCESS_KEY_ID=AKIA...
AWS_SECRET_ACCESS_KEY=...
AWS_DEFAULT_REGION=us-east-1
AWS_REGION=us-east-1
```

Do **not** set `AWS_PROFILE` — there is no `~/.aws/config` in the VM, and
setting it makes every call fail.

Treat these as live credentials in a shared place: Anthropic's docs say
environment variables are ordinary variables that any command in the session
can read, and anyone who can use the environment can read them. That is why
the policy above is narrow. Rotate the key with
`aws iam create-access-key` + `delete-access-key` on a schedule, and delete it
immediately if the environment is ever shared more widely.

Network secrets (the other box in the dialog) do not work for AWS: they attach
a header to requests outside the VM, while SigV4 has to sign the request
inside it.

## 5. First session checklist

Start a session on `Soakingarri-AI/SG-Backend` with the `SG-Backend`
environment and run:

```bash
bash scripts/cloud-bootstrap.sh     # starts Postgres/Redis, installs the API, migrates
aws sts get-caller-identity         # expect user/soakingarri-cloud-agent
aws s3 ls s3://soakingarri-rag-corpus/mineru/ | head
cd apps/api && python -m pytest tests -q && ruff check app tests
```

`cloud-bootstrap.sh` has to run once per session: a restored VM keeps its files
but not its running daemons.

## 6. Running work without the laptop

- A session keeps running after the browser is closed. It pauses a few minutes
  after Claude stops, and resumes on the next message.
- `/schedule` creates cloud scheduled tasks (one cloud session per run) for
  recurring jobs — for example a nightly check that the collector box is still
  uploading PDFs.
- `claude --teleport` pulls a cloud session down into this terminal; it does
  not work the other way round.
- Finished work is pushed to a branch; **Create PR** in the Changes card opens
  the pull request.

## 7. What cloud sessions cannot do (yet)

- **No SSH to the EC2 boxes.** Sandbox egress is an HTTPS proxy with a domain
  allowlist, so `ssh ec2-user@100.56.168.158` (port 22) does not work. Deploys
  stay on the laptop until SSM Session Manager is wired up, which needs
  `ssm:StartSession` on this user, `AmazonSSMManagedInstanceCore` on the
  instance roles, **and** the SSM actions added to the
  `soakingarri-workload-boundary` policy — the boundary currently allows only
  Bedrock, S3, S3 Vectors and Logs, so attaching the SSM policy alone does
  nothing.
- **No long jobs.** The MinerU conversions and the full corpus embedding run
  for hours; a sandbox that pauses when idle is the wrong place for them. Drive
  them from an EC2 instance and let the cloud session start, poll and report.
- **No prod database.** The VM's Postgres is a throwaway; prod stays on the
  API box.
