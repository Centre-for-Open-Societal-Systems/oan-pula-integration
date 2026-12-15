# Deployment

## The pipeline

One multibranch Jenkins job reads the [`Jenkinsfile`](../Jenkinsfile), as farmer-registry's does.

| Branch | Test | Build | Publish to ECR | Deploy to dev |
|---|---|---|---|---|
| `develop` (a push or a merge) | yes | yes | yes | yes |
| Pull requests and other branches | yes | yes | no | no |

* **Test**: the suite in [`ci/test.Dockerfile`](../ci/test.Dockerfile), with its own PostgreSQL.
* **Build**: the [`Dockerfile`](../Dockerfile) image, then a check that the API and the Celery app load in it.
* **Publish**: `aws-ecr-creds`, `ap-south-1`, repository `eoan/pula-integration/mavuno-import-api`, tag
  `<version>-develop.<build>`. [`ci/ecr_repository.py`](../ci/ecr_repository.py) creates the repository the first
  time, with immutable tags and scan on push.
* **Deploy (dev)**: on the `oan-ci-deploy` agent with `farmer-dev-kubeconfig`, `helm upgrade --install` of
  [`helm/oan-pula-integration`](../helm/oan-pula-integration) as release `oan-pula-integration` in namespace
  `farmer-services`, with [`helm/environments/dev.yaml`](../helm/environments/dev.yaml).

GitHub Actions ([`checks.yml`](../.github/workflows/checks.yml)) runs the tests, the image build and the chart
lint on every push and pull request.

## What gets installed in `farmer-services`

| Pod | Kind | What it does |
|---|---|---|
| `oan-pula-integration-api` | Deployment + Service (8010) | Receives Pula's batches |
| `oan-pula-integration-worker` | Deployment | Sends farmers to the registry |
| `oan-pula-integration-beat` | Deployment, always 1 | Schedules the worker every 30 s |
| `oan-pula-integration-redis` | Deployment + Service | Celery broker |
| `oan-pula-integration-postgres-0` | StatefulSet + 5 Gi ReadWriteOnce volume | The service's own database |

Nothing in the `farmer` or `commons` namespaces is changed by the pipeline.

## Before the first deploy

These are done once, by an administrator. The pipeline stops at "Deploy (dev)" until step 2 is done.

**Deploying before the registry accounts exist.** Once step 2 is done, the pipeline can deploy without steps 3
and 4. If the Secret is missing, it creates a starter one with what it can make itself: `POSTGRES_PASSWORD`,
`DATABASE_URL` and `MAVUNO_API_KEY`. The service then starts, keeps its own database and answers
`/mavuno/health` with `{"status":"ok","registry":"not configured"}`. Imports get `503` and nothing is stored, and
the worker sends nothing. Steps 3 and 4 add the registry settings to the same Secret, keeping these three values.
After that, restart the API and worker (`kubectl -n farmer-services rollout restart deploy`) or re-run the build.

1. **Jenkins**: a multibranch job for this repository, like farmer-registry's. It uses the existing credentials
   `aws-ecr-creds` and `farmer-dev-kubeconfig`, and the `oan-ci-deploy` agent.
2. **Access**: `aws-ecr-creds` may create and push to `eoan/pula-integration/*`. The deployer in
   `farmer-dev-kubeconfig` (`farmer:farmer-ci`) cannot create namespaces, so an administrator creates
   `farmer-services` and binds the built-in `admin` role to `farmer-ci` in it, and nowhere else:
   `kubectl apply -f ci/k8s/farmer-services-deploy-rbac.yaml`. The pipeline does not create the namespace. The dev
   nodes have no kubelet ECR login, so the release keeps its own pull secret, `oan-pula-integration-ecr`. A hook
   Job writes it before every install or upgrade, and a CronJob refreshes it every 6 hours. Both get the token with
   the node's IAM role, as farmer-registry's charts do. That role must be allowed to read ECR
   (`ecr:GetAuthorizationToken` and pull on `eoan/pula-integration/*`).
3. **Registry accounts** (what `scripts/local_gen2_setup.sh` does on a local stack):
   * Keycloak, realm `staff`: confidential client `pula-writer` with a service account, given the
     `farmer-registry-staff-portal` roles **Data Editor** and **Intake Officer**.
   * Partner Management: partner `pula-partner` with an RS256 public key, key id `pula-dev-1`, approved.
   * Registry database: a login `pula_reader` with the `SELECT` grants of the script.
4. **The Secret** `oan-pula-integration` in `farmer-services` (after step 2, which creates the namespace):

   ```bash
   kubectl create secret generic oan-pula-integration -n farmer-services \
     --from-literal=POSTGRES_PASSWORD='<db password>' \
     --from-literal=DATABASE_URL='postgresql://mavuno:<db password>@oan-pula-integration-postgres:5432/mavuno_import' \
     --from-literal=MAVUNO_API_KEY='<the key Pula sends>' \
     --from-literal=MAVUNO_GEN2_CLIENT_SECRET='<pula-writer secret>' \
     --from-literal=MAVUNO_GEN2_REGISTRY_DATABASE_URL='postgresql://pula_reader:<password>@<registry db host>:5432/farmer_registry_db' \
     --from-file=MAVUNO_GEN2_SIGNING_PRIVATE_KEY_PEM=pula.key
   ```

   Optional keys: `MAVUNO_GEN2_ADMIN_API_KEY` (the `/admin` routes) and `MAVUNO_GEN2_APPROVER_CLIENT_SECRET`.

## Checking a deploy

```bash
kubectl get pods -n farmer-services -l app.kubernetes.io/instance=oan-pula-integration -o wide
kubectl logs -n farmer-services deploy/oan-pula-integration-api --tail=50
kubectl port-forward -n farmer-services svc/oan-pula-integration-api 8010:8010
curl http://localhost:8010/mavuno/health        # {"status":"ok"}
```

`Missing settings: ...` in the API log names a key the service cannot start without (`DATABASE_URL` or
`MAVUNO_API_KEY`). `Registry not configured, imports are refused until these are set: ...` names the registry
settings still missing from the Secret or from `helm/environments/dev.yaml`.

## Pula's access

The API is internal until `api.ingress` is turned on in `helm/environments/dev.yaml`, with the host and the
ingress class the other dev services use.
