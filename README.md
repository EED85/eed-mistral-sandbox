# eed_package_template

## Sandbox container image

Version tags matching `X.Y.Z` publish the development container image to
`ghcr.io/eed85/eed-mistral-sandbox:X.Y.Z`. The image is built from
`.devcontainer/Dockerfile` and contains the base Mistral Vibe environment; wiki
tools and wiki content belong in separate repositories.

The first published image is private by default. Change the package visibility
to **Public** in GitHub Packages before using it as a base image in other
public repositories. To automatically rebuild `eed-wiki-runtime` after a
version is published, configure a repository secret named
`WIKI_RUNTIME_DISPATCH_TOKEN` with permission to dispatch workflows in that
repository. The runtime rebuild workflow can also be started manually.

## Creating a New Repository from This Template

1. In the EED-Solutions organization, create a new repository using this template and assign it a new name, such as `eed_my_new_package`.
2. Create a new branch (e.g., `repo_configuration`).
3. Rename the directory `src/eed_package_template` to match your new package name (e.g., `src/eed_my_new_package`).
4. Delete the `uv.lock` file.
5. Update `project.toml` by renaming `eed-package-template` to your new package name (e.g., `eed-my-new-package`). set version to ``0.1.0``. Update your decription.
6. Set up a virtual environment using `uv`.
7. Install pre-commit hooks.
8. Update Readme:

Remove section ``## Creating a New Repository from This Template``


Add a note indicating the commit ID from which this repository was created, for example:
   ```
   - created from this template: https://github.com/EED-Solutions/eed_package_template/releases/tag/0.1.0
   ```

9. Use VS Code's find and replace feature to update all instances of `eed_package_template` with your new package name.
10. Commit all changes, create a pull request, and ensure all CI pipelines pass.
11. Update repository settings as needed (e.g., import branch/tag rulesets, general settings). For more information, see [this guide](https://eed-solutions.atlassian.net/wiki/x/BIA8Mw) (private access). Rulesets are documented under ``.github\rulesets`` and can be imported.
12. Merge the pull request and create the initial release (e.g., `0.1.0`).

## Github actions

Workflows are centraly hosted in EED_Solutions/eed_gha_workflows.
Please check for more details here.

## Development container

The Dev Container and Docker Compose use the same image, built from
[`.devcontainer/Dockerfile`](.devcontainer/Dockerfile).

Run these commands in PowerShell from the repository root (the folder
containing `docker-compose.yml`). The Mistral API key is stored in the
encrypted, git-ignored `credentials.duckdb` vault; it is not passed via Compose
or baked into the Docker image.

Build and start the service in the background:

```powershell
docker compose build
docker compose up -d ai
```

Docker Desktop must be running. Enable **Start Docker Desktop when you sign in**
in its General settings if you want it available after signing into Windows.
The container uses `restart: unless-stopped`, so Docker Desktop restarts it
after a Windows reboot unless you explicitly stopped it.

Manage and connect to the container:

```powershell
docker compose ps -a          # list this project's containers
docker ps -a                  # list all containers on this Docker engine
docker compose exec ai bash   # open a shell in the running container
docker compose exec ai vibe   # launch the interactive Mistral CLI
docker compose logs -f ai     # follow container logs
docker compose restart ai     # restart the service
docker compose stop ai        # stop it; keeps the container and data
docker compose start ai       # start a stopped container again
```

`docker compose up -d ai` also starts (or creates) the service. To remove the
containers and network while keeping the named Vibe and Open WebUI data
volumes, use `docker compose down`. **Do not use `docker compose down -v`**
unless you intend to delete those volumes and their saved local state. With
the local override, Open WebUI data is in the OneDrive bind mount instead.

In VS Code, choose **Reopen in Container** to use the same Compose service. The
project files are mounted at `/workspace`; Vibe's `~/.vibe` data is stored in
a named Docker volume and survives container recreation. The LiteLLM task
unlocks the credentials vault when it starts; changes to the Mistral key take
effect the next time that task is started.

To back up one user's Vibe conversations outside Docker, you can bind-mount
`/home/vscode/.vibe` to that user's folder on a synced drive (for example,
OneDrive) by adding this to the local-only `docker-compose.override.yml`:

```yaml
services:
  ai:
    volumes:
      - type: bind
        source: 'C:/Users/<your-user>/OneDrive/Documents/vibe-data'
        target: /home/vscode/.vibe
```

Replace the example source with an existing folder on your machine. Stop the
container and copy any existing Vibe data from the `vibe-home` Docker volume
into it before switching; Compose does not migrate that data automatically.
Keep this folder private to that user and avoid using it concurrently from
multiple Vibe instances. A sync service can provide off-device backup, but
check that it has finished syncing before relying on a recent conversation
being backed up.

### VS Code tasks on Windows

The repository includes Docker management tasks in `.vscode/tasks.json`. To run
them against Docker Desktop on Windows, open the repository in a regular local
VS Code window (not a window attached to the Dev Container). Tasks run where
the current VS Code workspace runs; in a Dev Container window, they would run
inside that container instead.

Open **Terminal > Run Task...** or press `Ctrl+Shift+P` and choose **Tasks: Run
Task**. **Docker: Start development container** first starts Docker Desktop,
waits for its engine, then builds and starts the service. You can also run
**Docker: Start Docker Desktop** on its own. Other tasks include building the
image, listing containers, following logs, opening a container shell,
launching Vibe, stopping all Vibe sessions (requires typing `KILL` to confirm),
starting LiteLLM, starting Claude Code, starting/stopping Open WebUI, restarting,
stopping, and starting the service. **Docker: Stop and remove
container (keep data)** runs `docker compose down`; it preserves the named Vibe
and Open WebUI volumes. Each run of **Mistral Vibe: Start assistant** or
**Claude CLI: Start assistant** opens a new terminal. Switch between their
terminals in VS Code's Terminal panel.

Mistral Vibe is the interactive coding assistant CLI, similar in purpose to
Claude Code. Start it in the project from the container:

```sh
docker compose exec ai vibe
```

Vibe keeps its own sign-in state in the local Docker volume. Its authentication
is independent of the encrypted vault used by the LiteLLM task.

The project-level `.vibe/config.toml` adds Codestral, Mistral Large, Mistral
Small, and GLM 5.3 Flash (Mistral Hosted) as selectable model presets. It uses
Vibe's existing Mistral sign-in; no API key is stored in this file. Restart
Vibe from the workspace to load the presets. The project must be trusted for
Vibe to load project-level configuration.

The container also includes `eza`, `fzf`, and Starship. Starship is the default
prompt in interactive Bash shells; fzf's Bash key bindings are loaded on shell
startup (for example, `Ctrl+R` for history search and `Ctrl+T` for file
search). DuckDB 2.0.1 is installed with the `encodings`, `excel`, `httpfs`,
`quack`, `sqlite`, and `ducklake` core extensions.

#### Encrypted credential vault and LiteLLM

LiteLLM's proxy extra is installed as a `uv` development dependency. The
**LiteLLM: Start server** task prompts for the vault passphrase without
echoing it, reads the Mistral key from `credentials.duckdb`, and does not
write a plaintext credential file. The database is encrypted by DuckDB; keep
its passphrase private and maintain a secure backup.

Create and populate the vault once from a Bash shell in the container. Start
one with `docker compose exec ai bash`, then run these commands from
`/workspace`. The Mistral API key is entered invisibly:

```bash
read -r -s -p "New vault passphrase: " CREDENTIALS_DB_PASSWORD
printf '\n'
export CREDENTIALS_DB_PASSWORD

duckdb -c "
ATTACH 'credentials.duckdb' AS vault
    (ENCRYPTION_KEY getenv('CREDENTIALS_DB_PASSWORD'));
CREATE TABLE vault.credentials (
    service VARCHAR NOT NULL,
    name VARCHAR NOT NULL,
    secret_value VARCHAR NOT NULL,
    PRIMARY KEY (service, name)
);
"

read -r -s -p "Mistral API key: " MISTRAL_API_KEY
printf '\n'
export MISTRAL_API_KEY

duckdb -c "
ATTACH 'credentials.duckdb' AS vault
    (ENCRYPTION_KEY getenv('CREDENTIALS_DB_PASSWORD'));
INSERT INTO vault.credentials VALUES
    ('mistral', 'api_key', getenv('MISTRAL_API_KEY'));
"

unset CREDENTIALS_DB_PASSWORD MISTRAL_API_KEY
```

This is a one-time initialization; it creates `credentials.duckdb` in the
workspace.

Run **LiteLLM: Start server** first and leave its terminal running. Then run
**Claude CLI: Start assistant** in another terminal. Choose
`mistral-large-latest` (default), `mistral-small-latest`, `codestral-latest`,
or **GLM 5.3 Flash (Mistral Hosted)** in the task prompt. LiteLLM exposes the
proxy on localhost port 4000 while it is running. Proxy authentication is disabled
with LiteLLM's `dangerously_permit_weak_or_unset_master_key` development
setting; the Compose port is bound to `127.0.0.1`. Claude Code receives a
non-secret placeholder bearer token because it expects a gateway credential;
LiteLLM ignores it when proxy authentication is disabled. Do not expose this
unauthenticated proxy beyond localhost.

The LiteLLM model IDs are `mistral/mistral-large-latest`,
`mistral/mistral-small-latest`, `mistral/codestral-latest`, and
`mistral/zai-glm-5-3-flash`. Claude Code is the client here; Mistral hosts
and serves the selected model.

To test the proxy-to-Mistral connection, run this from a second shell in the
container while LiteLLM is running:

```bash
curl --fail-with-body --silent --show-error \
  http://127.0.0.1:4000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"mistral-large-latest","messages":[{"role":"user","content":"Reply with OK only."}],"max_tokens":64}'
```

This sends a real Mistral request and may incur PAYG charges. A `401` with
`Invalid API Key` means Mistral rejected the credential in the vault; replace
that credential and restart LiteLLM. Repeated failed requests may then produce
a `429` while LiteLLM cools down the failed deployment. To test a different
model, replace the request's `model` with `mistral-small-latest`,
`codestral-latest`, or `zai-glm-5-3-flash`.

#### Open WebUI

Open WebUI connects directly to Mistral's OpenAI-compatible API; it does not
depend on the LiteLLM server. It uses the pinned slim image because inference
runs remotely at Mistral, not in this container. `mistral-small-latest` is the
default model for new chats; other available models remain selectable in the
model menu. The **Open WebUI: Start** VS Code task builds and starts its
separate container, prompts for the vault
passphrase without echoing it, and reads the existing `mistral/api_key`
credential shared with LiteLLM.
The key is passed to the running Open WebUI process only. It is not stored in
Compose configuration or Open WebUI's persistent settings. Open WebUI is
available at <http://localhost:3000> and is bound to this computer's loopback
interface only. CORS is limited to the localhost origins. Its Compose network
is separate from the `ai` service; the only model-provider traffic is outbound
HTTPS to Mistral.

`ENABLE_PERSISTENT_CONFIG=False` is required so the vault-fed API key remains
environment-only. As a trade-off, changes to Admin settings that Open WebUI
classifies as persistent configuration will revert on restart; accounts, chats,
and imported workspace skills remain stored in the data directory.

No additional key or vault entry is needed: Open WebUI reads the existing
`mistral/api_key` row but sends requests directly to Mistral, not through
LiteLLM. Both apps therefore share the key's usage limits and revocation; using
a separate Mistral key would allow independent rotation and usage tracking.

**Open WebUI: Start** creates the container in the background, then runs the
vault-unlock prompt and WebUI server through an interactive container session.
Keep that task terminal open while using Open WebUI at <http://localhost:3000>.
Create the first Open WebUI account in the browser; it is separate from
Vibe/Claude authentication. Use **Open WebUI: Stop** to stop the service
container. Ctrl+C stops the foreground server; run the Stop task afterwards
before starting a new session.

To copy the existing Vibe/Claude skills into Open WebUI, sign in, open
**Workspace > Skills**, open the menu beside **Create**, and choose **Import
folder**. Select the local skills directory and review the import preview.
Open WebUI stores its own copy, so re-import and replace skills after changing
the source folder. These imported skills provide instructions and supporting
files; they do not automatically execute scripts or stay live-synced with the
Vibe/Claude folder.

Open WebUI's data directory, including its chat database and uploaded files,
is bound to the local OneDrive folder configured in
`docker-compose.override.yml`, separate from Vibe and Claude histories. Keep
this to one running Open WebUI instance. OneDrive file synchronization is not
a transactional backup for a live SQLite database; stop Open WebUI before
manually copying or restoring its data, and check OneDrive for sync conflicts.

Mistral can stream `thinking` and `text` as structured objects inside
`delta.content`, while Open WebUI expects that field to be a string. This makes
the objects appear as raw text in the chat; it is not debug mode. To display
reasoning in Open WebUI's normal reasoning panel, create a Filter in the
Open WebUI Admin Panel > Functions and paste the contents of
`.devcontainer/open_webui_mistral_thinking_filter.py`. Activate the filter and
make it global. Keep streamed responses enabled. The filter only changes the
recognized Mistral block shape and leaves other responses alone.

#### Reading files from `/data/read`

The local override mounts the existing input folder into Open WebUI at
`/data/read` as read-only. To let chats list and process files, create a Tool
under **Workspace > Tools** and paste
`.devcontainer/open_webui_input_tools.py`. The tool is restricted to that
folder and supports listing, UTF-8 text files, PDF text extraction, and German
or English image OCR. Pass paths relative to `/data/read`. PDF extraction reads
embedded text; scanned-only PDFs are not OCR-processed yet. PDF and image file
sizes and output are capped. After importing, grant read access to the Open
WebUI accounts or groups that should use it. Keep permission to create or edit
Tools limited to trusted admins; Workspace Tools execute Python inside the
Open WebUI server.

Image OCR runs locally with Tesseract. The image-reading tool also sends a
resized copy to Mistral Small for visual understanding, so image contents leave
the computer and may incur PAYG usage. Users can ask a question about the
image; the tool returns the answer together with local OCR text. Do not use
this option for images you do not want sent to Mistral. These tools are
available to all Open WebUI users granted access, and all users share the same
read-only `/data/read` files.

#### Reading files from Vibe and Claude

The standard `ai` image includes local German and English Tesseract OCR, plus
Python dependencies for image OCR and PDF text extraction. Rebuild and
recreate it with `docker compose up -d --build ai`. Vibe and Claude can then
run the shared `read-input` command from their terminal tools:

```sh
read-input list
read-input text "notes/meeting.md"
read-input pdf "reports/summary.pdf" --start-page 1 --page-count 10
read-input image "photos/receipt.jpg"
```

Paths are relative to the read-only `/data/read` mount. The helper also
supports `.txt`, `.md`, `.csv`, `.json`, and `.log` text files. Image OCR runs
locally and does not send files to Mistral or incur API charges. PDF reading
extracts embedded text only; scanned PDFs are not OCR-processed. Image
understanding beyond text recognition must be provided separately by the
selected model and its vision support.

### Local Windows folders

The local-only `docker-compose.override.yml` mounts these Windows folders into
the relevant containers:

| Local host folder (set in the ignored override) | Container path | Access |
| --- | --- | --- |
| `<OneDrive root>/ai/read` | `/data/read` | Read-only |
| `<workspace parent>` | `/host/github` | Read/write |
| `<private skills folder>` | `/home/vscode/.agents/skills` | Read-only |
| `<private skills folder>` | `/home/vscode/.claude/skills` | Read-only |
| `<workspace>/credentials.duckdb` | `/run/credentials/credentials.duckdb` | Read-only |
| `<OneDrive root>/ai/open-webui` | `/app/backend/data` | Read/write |
| `<OneDrive root>/ai/write` | `/data/write` | Read/write |

Vibe automatically discovers skills under `/home/vscode/.agents/skills`.
Claude Code discovers personal skills under `/home/vscode/.claude/skills`;
they must use Claude-compatible `SKILL.md` files and can be listed with
`/skills` or invoked by name, such as `/skill-name`. Both mounts point to the
same local skills folder. Run `/reload` in an existing Vibe session to discover
new or changed skills; restart Claude Code after changing a skill.
These host-path placeholders intentionally omit personal machine paths; set
the actual paths only in your local, untracked `docker-compose.override.yml`.

Inside the local container, these container paths are also available through
environment variables:

| Variable | Value |
| --- | --- |
| `DATA_READ_DIR` | `/data/read` |
| `HOST_DEV_DIR` | `/host/dev` |
| `DATA_WRITE_DIR` | `/data/write` |

For example, Python can read them like this:

```python
import os
from pathlib import Path

read_dir = Path(os.environ["DATA_READ_DIR"])
write_dir = Path(os.environ["DATA_WRITE_DIR"])
```

The variables contain container paths, not Windows paths. In Codespaces, where
the local Windows folders are not mounted, these optional variables are empty.

This override file is git-ignored and is automatically merged by Docker Compose
when run from this repository on this PC. It is intentionally not present in
GitHub Codespaces, where those Windows drives do not exist; Codespaces uses
only the regular `docker-compose.yml`. Start or recreate the local service
after changing mounts with:

```powershell
docker compose up -d --force-recreate ai
```

## Other

Test EED85-machine
