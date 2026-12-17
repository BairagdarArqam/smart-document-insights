# Deploying to Google Cloud Run

The app runs as one container on Cloud Run, with Chroma and SQLite inside it. Read
"Hosting notes" in [PLAN.md](PLAN.md) first: data lives in the instance's memory and is
lost when the instance stops, so the service runs with **max instances = 1**.

Commands are for Git Bash on Windows. Replace the values in the first step with your own.
Nothing here has been run yet: check each step's output before the next one.

## 0. Before you start

- Install the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) and create a
  project in the Cloud console.
- Link a billing account to the project. Cloud Run needs one even inside the free tier.
  Set a budget alert (Billing → Budgets & alerts), e.g. ₹200, so a mistake can't cost much.
- Check prices for your region on the [Cloud Run pricing](https://cloud.google.com/run/pricing)
  and [Artifact Registry pricing](https://cloud.google.com/artifact-registry/pricing) pages.
  The image is well over 1 GB (torch and the embedding model), more than Artifact
  Registry's free storage, so expect a small monthly storage charge; delete old images to keep it small.
- Docker is not needed locally: Cloud Build builds the image in Google Cloud.

## 1. Settings for this shell

```bash
PROJECT_ID=your-project-id
REGION=asia-south1            # Mumbai; any Cloud Run region works
REPO=sdi                      # Artifact Registry repository name
SERVICE=smart-document-insights
IMAGE=$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/app
```

## 2. Log in and pick the project

```bash
gcloud auth login
gcloud config set project $PROJECT_ID
gcloud config set run/region $REGION
```

## 3. Turn on the services (once)

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com secretmanager.googleapis.com
```

## 4. Create the image repository (once)

```bash
gcloud artifacts repositories create $REPO --repository-format=docker \
  --location=$REGION --description="Smart Document Insights images"
```

## 5. Store the Groq key as a secret (once)

The key never goes into the image, the command line history or git. Paste it when `read`
asks (it is not shown):

```bash
read -s -p "Groq API key: " GROQ_KEY; echo
printf '%s' "$GROQ_KEY" | gcloud secrets create groq-api-key --data-file=-
unset GROQ_KEY
```

Let Cloud Run's service account read it. By default that is the Compute Engine default
service account:

```bash
PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')
gcloud secrets add-iam-policy-binding groq-api-key \
  --member="serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

To change the key later: `printf '%s' "$NEW_KEY" | gcloud secrets versions add groq-api-key --data-file=-`,
then deploy again (step 7) so the new version is read.

## 6. Build the image with Cloud Build

From the repository root. `.dockerignore` keeps `.env`, `venv`, local data, `eval/` and
`tests/` out of the upload. The build installs CPU-only torch and downloads the embedding
model into the image, so it takes several minutes.

```bash
TAG=$(git rev-parse --short HEAD)
gcloud builds submit --tag $IMAGE:$TAG --timeout=40m .
```

If the default build machine runs out of memory or time, add `--machine-type=e2-highcpu-8`
(paid by the minute). If the build fails with a permission error on pushing the image, the
build's service account needs the Artifact Registry Writer role
(`roles/artifactregistry.writer`) on the project; the error message names the account.

After the first successful build, tick the Dockerfile item in `docs/PLAN.md`, Phase 5.

## 7. Deploy

```bash
gcloud run deploy $SERVICE \
  --image $IMAGE:$TAG \
  --region $REGION \
  --allow-unauthenticated \
  --memory 2Gi \
  --cpu 1 \
  --min-instances 0 \
  --max-instances 1 \
  --concurrency 20 \
  --timeout 300 \
  --set-secrets GROQ_API_KEY=groq-api-key:latest \
  --set-env-vars LOG_LEVEL=INFO
```

Why these values:

| Flag | Why |
| --- | --- |
| `--max-instances 1` | Each instance has its own Chroma and SQLite. With two, an upload could land on one and the next question on the other. |
| `--min-instances 0` | Scales to zero when idle, so it stays inside the free tier. The cost: a cold start (loading the model) and losing uploaded documents after about 15 idle minutes. |
| `--memory 2Gi` | The embedding model, torch and the stored data (in memory, under `/tmp`) must fit. |
| `--timeout 300` | Ingesting a long PDF and generating a report run inside the request. |
| `--allow-unauthenticated` | The app has no login; workspaces are separated by a random ID per browser. Rate limits per IP apply. |

Leave CPU allocation at the default (only during requests). The app needs no background
work: idle-workspace cleanup runs inside requests, at most once an hour.

Other settings keep their defaults from `app/config.py`. Uploads are limited to 30 MB per
request because Cloud Run refuses requests over 32 MiB.

## 8. Check it

```bash
URL=$(gcloud run services describe $SERVICE --region $REGION --format='value(status.url)')
curl -s $URL/health
```

Then open `$URL` on a phone: upload a test document from `eval/docs/`, ask a question, open
its Overview. Logs:

```bash
gcloud run services logs read $SERVICE --region $REGION --limit 50
```

(If your gcloud version says the command is unknown, use `gcloud beta run services logs read`,
or open the service's Logs tab in the Cloud console.)

The startup log has a line "Embedding model loaded in … s"; that is most of a cold start.

## Updating

Repeat steps 6 and 7 with the new commit. Every deploy starts a new instance, so documents
uploaded before it are gone.

## Cleaning up

```bash
gcloud run services delete $SERVICE --region $REGION
gcloud artifacts repositories delete $REPO --location $REGION
gcloud secrets delete groq-api-key
```
