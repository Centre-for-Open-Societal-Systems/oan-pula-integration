// One multibranch job, as farmer-registry's. Every branch and pull request is tested and built.
// Only develop and staging (not a pull request) go on to publish the image to ECR and deploy it:
// develop to dev, staging to staging, both in namespace farmer-services, next to that environment's
// Farmer Registry (namespace farmer).
// What has to exist first is in docs/DEPLOYMENT.md.
pipeline {
    agent any
    options {
        disableConcurrentBuilds()
        timestamps()
        timeout(time: 40, unit: 'MINUTES')
    }
    environment {
        AWS_REGION = 'ap-south-1'
        ECR_REPOSITORY = 'eoan/pula-integration/mavuno-import-api'
        HELM_RELEASE = 'oan-pula-integration'
        HELM_NAMESPACE = 'farmer-services'
        // The branch picks the environment: staging deploys to the staging cluster, develop to dev.
        DEPLOY_ENVIRONMENT = "${env.BRANCH_NAME == 'staging' ? 'staging' : 'dev'}"
        KUBECONFIG_CREDENTIAL = "${env.BRANCH_NAME == 'staging' ? 'staging-farmer-kubeconfig' : 'farmer-dev-kubeconfig'}"
        // The secret the chart reads its credentials from; created by an administrator, never by CI.
        APP_SECRET = 'oan-pula-integration'
    }
    stages {
        stage('Test') {
            steps {
                checkout scm
                script {
                    def version = sh(returnStdout: true,
                        script: '''sed -n 's/^version = "\\(.*\\)"$/\\1/p' pyproject.toml | head -n 1''').trim()
                    if (!(version ==~ /[0-9]+\.[0-9]+\.[0-9]+.*/)) {
                        error("Could not read the version from pyproject.toml: '${version}'")
                    }
                    def branch = (env.BRANCH_NAME ?: 'local').replaceAll('[^A-Za-z0-9.-]', '-').toLowerCase()
                    // Tags are immutable in ECR: the build number makes each one new.
                    env.IMAGE_TAG = "${version}-${branch}.${env.BUILD_NUMBER}"
                    env.SOURCE_COMMIT = sh(returnStdout: true, script: 'git rev-parse --verify HEAD').trim()
                }
                sh '''
                    set -eu
                    docker build -f ci/test.Dockerfile -t "oan-ci/pula-tests:$IMAGE_TAG" .
                    docker run --rm "oan-ci/pula-tests:$IMAGE_TAG"
                '''
            }
        }
        stage('Build') {
            steps {
                sh '''
                    set -eu
                    docker build --label "org.opencontainers.image.revision=$SOURCE_COMMIT" \
                      -t "oan-ci/mavuno-import-api:$IMAGE_TAG" .
                    # The API and the Celery app load in the image, offline.
                    docker run --rm --network none --entrypoint python "oan-ci/mavuno-import-api:$IMAGE_TAG" \
                      -c "import mavuno_import_api.main, mavuno_import_api.celery_app"
                '''
            }
        }
        stage('Publish') {
            when { allOf { anyOf { branch 'develop'; branch 'staging' }; not { changeRequest() } } }
            steps {
                withCredentials([[$class: 'AmazonWebServicesCredentialsBinding', credentialsId: 'aws-ecr-creds']]) {
                    script {
                        env.ECR_REGISTRY = sh(returnStdout: true, script: '''
                          set +x
                          account=$(aws sts get-caller-identity --query Account --output text)
                          case "$account" in *[!0-9]*|'') exit 1 ;; esac
                          test "${#account}" = 12
                          printf '%s.dkr.ecr.%s.amazonaws.com' "$account" "$AWS_REGION"
                        ''').trim()
                    }
                    sh '''
                        set -eu
                        set +x
                        export DOCKER_CONFIG
                        DOCKER_CONFIG=$(mktemp -d)
                        trap 'rm -rf "$DOCKER_CONFIG"' EXIT
                        aws ecr get-login-password --region "$AWS_REGION" |
                          docker login --username AWS --password-stdin "$ECR_REGISTRY"
                        python3 ci/ecr_repository.py ensure "$ECR_REPOSITORY"
                        image="$ECR_REGISTRY/$ECR_REPOSITORY:$IMAGE_TAG"
                        docker tag "oan-ci/mavuno-import-api:$IMAGE_TAG" "$image"
                        docker push "$image"
                        digest=$(aws ecr describe-images --region "$AWS_REGION" --repository-name "$ECR_REPOSITORY" \
                          --image-ids "imageTag=$IMAGE_TAG" --query 'imageDetails[0].imageDigest' --output text)
                        echo "published $image ($digest)"
                        printf '%s' "$digest" > .image-digest
                        docker rmi "$image" >/dev/null || true
                    '''
                    script {
                        // The chart published to oan-helm pins the image by this digest (stage Chart).
                        env.IMAGE_DIGEST = readFile('.image-digest').trim()
                        if (!(env.IMAGE_DIGEST ==~ /sha256:[0-9a-f]{64}/)) {
                            error("Could not read the published image's digest: '${env.IMAGE_DIGEST}'")
                        }
                    }
                }
            }
        }
        stage('Deploy') {
            when {
                beforeAgent true
                allOf { anyOf { branch 'develop'; branch 'staging' }; not { changeRequest() } }
            }
            agent { label 'oan-ci-deploy' }
            options { timeout(time: 15, unit: 'MINUTES') }
            steps {
                checkout scm
                withCredentials([file(credentialsId: env.KUBECONFIG_CREDENTIAL, variable: 'KUBECONFIG')]) {
                    sh '''
                        set -eu
                        echo "Deploying $IMAGE_TAG to $DEPLOY_ENVIRONMENT, namespace $HELM_NAMESPACE"
                        # The namespace and the deployer's access to it are made by an administrator, on each
                        # cluster (ci/k8s/farmer-services-deploy-rbac.yaml): farmer-ci may not read or create
                        # namespaces at cluster scope, so it looks for the Secret inside it instead.
                        if ! found=$(kubectl get secret "$APP_SECRET" -n "$HELM_NAMESPACE" -o name 2>&1); then
                          case "$found" in
                            *NotFound*)
                              # A first deploy: a starter Secret with what CI can make itself, the
                              # service's own database password and API key. The service starts and
                              # refuses imports until scripts/dev_gen2_setup.sh adds the registry
                              # settings; it keeps these values. No value reaches the log.
                              { set +x; } 2>/dev/null
                              echo "Secret $APP_SECRET not found: creating a starter one (registry settings come from scripts/dev_gen2_setup.sh)"
                              dir=$(mktemp -d)
                              trap 'rm -rf "$dir"' EXIT
                              random() { head -c 24 /dev/urandom | od -An -tx1 | tr -d '[:space:]'; }
                              password=$(random)
                              printf '%s' "$password" > "$dir/POSTGRES_PASSWORD"
                              printf 'postgresql://mavuno:%s@%s-postgres:5432/mavuno_import' "$password" "$HELM_RELEASE" > "$dir/DATABASE_URL"
                              random > "$dir/MAVUNO_API_KEY"
                              kubectl create secret generic "$APP_SECRET" -n "$HELM_NAMESPACE" \
                                --from-file="$dir/POSTGRES_PASSWORD" --from-file="$dir/DATABASE_URL" \
                                --from-file="$dir/MAVUNO_API_KEY"
                              set -x
                              ;;
                            *)
                              echo "$found" >&2
                              echo "Cannot read Secret $APP_SECRET in namespace $HELM_NAMESPACE: the namespace or the deployer's access to it is missing, see docs/DEPLOYMENT.md" >&2
                              exit 1
                              ;;
                          esac
                        fi
                        helm upgrade --install "$HELM_RELEASE" helm/oan-pula-integration \
                          --namespace "$HELM_NAMESPACE" \
                          -f "helm/environments/$DEPLOY_ENVIRONMENT.yaml" \
                          --set image.repository="$ECR_REGISTRY/$ECR_REPOSITORY" \
                          --set image.tag="$IMAGE_TAG" \
                          --wait --timeout 10m
                        kubectl get pods -n "$HELM_NAMESPACE" -l app.kubernetes.io/instance="$HELM_RELEASE" -o wide
                    '''
                }
            }
        }
        // The chart in oan-helm's channels, as the other application repositories publish theirs (oan-helm
        // docs/chart-channels.md), after the deploy succeeded: helm/oan-pula-integration with this build's image
        // pinned by digest, version <pyproject.toml version>-<branch>.<build> (= IMAGE_TAG), to oan-helm
        // repository/develop/ (develop) or repository/staging/ (staging: Rancher's oan-staging, from which UAT
        // installs). UNSTABLE (not failed) when it fails: the release already runs.
        stage('Chart') {
            when { allOf { anyOf { branch 'develop'; branch 'staging' }; not { changeRequest() } } }
            steps {
                catchError(buildResult: 'UNSTABLE', stageResult: 'UNSTABLE') {
                    script {
                        env.COMMIT_SUBJECT = sh(returnStdout: true, script: 'git log -1 --pretty=%s').trim()
                    }
                    withEnv(["IMAGE_REPOSITORY=${env.ECR_REGISTRY}/${env.ECR_REPOSITORY}"]) {
                        sh 'python3 ci/package_chart.py package'
                    }
                    withCredentials([usernamePassword(credentialsId: 'oan-helm-fork-token',
                                                      usernameVariable: 'GH_USER', passwordVariable: 'GH_TOKEN')]) {
                        sh 'python3 ci/package_chart.py publish'
                    }
                }
            }
        }
    }
    post {
        always {
            sh '''
                docker rmi "oan-ci/pula-tests:$IMAGE_TAG" "oan-ci/mavuno-import-api:$IMAGE_TAG" >/dev/null 2>&1 || true
            '''
        }
    }
}
