pipeline {
    agent any

    environment {
        DOCKERHUB_USER = 'ajay049'
        BACKEND_IMAGE  = "${DOCKERHUB_USER}/infrapulse-backend"
        FRONTEND_IMAGE = "${DOCKERHUB_USER}/infrapulse-frontend"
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
    }

    post {
        always {
            sh 'docker logout || true'
            sh 'docker image prune -f || true'
        }
    }
}
