pipeline {
    agent any

    environment {
        DOCKERHUB_USER = 'ajay049'
        BACKEND_IMAGE  = "${DOCKERHUB_USER}/infrapulse-backend"
        FRONTEND_IMAGE = "${DOCKERHUB_USER}/infrapulse-frontend"
        EC2_HOST       = 'status.pdfora.com'
    }

    stages {
        stage('Checkout Code') {
            steps {
                checkout scm
            }
        }

        stage('Build Docker Images') {
            steps {
                sh 'docker build -t ${BACKEND_IMAGE}:latest -t ${BACKEND_IMAGE}:jenkins-${BUILD_NUMBER} ./backend'
                sh 'docker build -t ${FRONTEND_IMAGE}:latest -t ${FRONTEND_IMAGE}:jenkins-${BUILD_NUMBER} ./frontend'
            }
        }

        stage('Push to Docker Hub') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'dockerhub-creds',
                    usernameVariable: 'DOCKER_USER',
                    passwordVariable: 'DOCKER_PASS'
                )]) {
                    sh 'echo "$DOCKER_PASS" | docker login -u "$DOCKER_USER" --password-stdin'
                    sh 'docker push ${BACKEND_IMAGE}:latest'
                    sh 'docker push ${BACKEND_IMAGE}:jenkins-${BUILD_NUMBER}'
                    sh 'docker push ${FRONTEND_IMAGE}:latest'
                    sh 'docker push ${FRONTEND_IMAGE}:jenkins-${BUILD_NUMBER}'
                }
            }
        }

        stage('Deploy to AWS EC2') {
            steps {
                withCredentials([sshUserPrivateKey(
                    credentialsId: 'ec2-ssh-key',
                    keyFileVariable: 'SSH_KEY',
                    usernameVariable: 'SSH_USER'
                )]) {
                    sh '''
                        ssh -i "$SSH_KEY" -o StrictHostKeyChecking=no "$SSH_USER@$EC2_HOST" "
                            cd ~/infrapulse &&
                            docker compose -f docker-compose.prod.yml pull &&
                            docker compose -f docker-compose.prod.yml up -d &&
                            docker image prune -f
                        "
                    '''
                }
            }
        }
    }

    post {
        always {
            sh 'docker logout || true'
            sh 'docker image prune -f || true'
        }
    }
}
