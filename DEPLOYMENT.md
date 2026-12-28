# Folio | Run a private portfolio demo

[Watch the 32-second walkthrough](docs/folio-demo.mp4) · [Project overview](README.md)

Use the Docker version for a screen share. The demo runs two small models locally and serves three fictional policy PDFs. It has no upload, delete or OpenAI API routes. The personal app on port 8000 still supports uploads and optional cloud answers.

## 1. Start on a Mac

Install [Docker Desktop for Apple silicon](https://docs.docker.com/desktop/setup/install/mac-install/) and open it. Wait for the engine to start. Use Docker Compose v2 with support for `--wait`. In Terminal, open the folder containing `compose.yaml` and run these commands.

```bash
docker compose up --build -d --wait
docker compose ps
python3 check_demo.py
```

The first build needs internet access to download Python, dependencies and about 120 MB of model files. The build checks model digests and loads both models. No API key is required. The test script uses only Python 3's standard library. Expect three lines beginning with **OK**.

Open [Folio demo](http://127.0.0.1:8080). The sidebar should say **Sample library**. Questions reach the machine running Folio. Use fictional examples and close the tab to clear the recent questions.

| Try this | What to show |
| --- | --- |
| How much can I spend on dinner while traveling? | Open page 2 of Travel and Expenses. The highlighted paragraph explains the $75 limit and exclusions. |
| What is the dental insurance deductible? | Folio reports insufficient evidence for this question. |
| When should I report a lost laptop? | Open the Security Playbook to check the 15-minute deadline. |

Stop the demo from the same directory.

```bash
docker compose down
```

To start again without rebuilding, run `docker compose up -d --wait`. If a check fails, run `docker compose logs --tail 50 folio`. If port 8080 is occupied, stop the other service before starting Folio. For a corporate TLS proxy, use your organization's approved CA bundle as a BuildKit secret with `docker build --secret id=build_ca,src=/path/to/ca-bundle.pem -t folio-demo:3 .`, then run `docker compose up -d --no-build --wait`.

## 2. Optional private demo on AWS or Azure

Only use this path if you already have a Linux VM you control and accept its costs. A local screen share or the video is enough for a portfolio. The following steps assume SSH key access, a current Docker Engine (28 or newer), Compose v2, Python 3 and Git. Allow room for the build and models. A practical starting point is 2 vCPUs and 4 GB RAM.

1. In the EC2 security group or Azure network security group, restrict SSH to your own IP. Leave ports 8000 and 8080 closed to inbound traffic. Use a dedicated VM with no untrusted local users.
2. After you have pushed the project, sign in to the VM and clone your repository. Replace the example URL if you used a different name. Use your existing Git authentication for a private repository.

```bash
git clone https://github.com/CodeOfGodMaster/Folio-RAG-Document-Assistant.git folio-demo
cd folio-demo
docker compose up --build -d --wait
python3 check_demo.py
```

3. On your Mac, replace `USER` and `VM` with your SSH username and host. Keep the tunnel open while presenting.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8090:127.0.0.1:8080 USER@VM
```

4. Open [the tunneled demo](http://127.0.0.1:8090) on the Mac. Press Control+C to close the tunnel. On the VM, run `docker compose down` from the project folder. Cloud compute, disk and IP charges may continue until you stop or release the associated resources.

## Boundaries

The container runs as UID 10001 with a read-only filesystem, temporary working storage and no host data mounts. Compose binds the port to loopback and requests a two-CPU limit and 1.5 GiB of memory. The API permits two active searches at a time. It has no user accounts. Keep the demo private. A public service would need authentication, abuse controls, monitoring and a separate privacy review. Keep the three sample PDFs fictional. Check the model licenses before distributing a prebuilt image.
