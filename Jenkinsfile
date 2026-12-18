// CI for garden (#45): unit and acceptance tests on every push and pull request.
//
// Use it from a Multibranch Pipeline (or GitHub Organization) job on hesco/garden_plan: Jenkins finds this file,
// builds each branch and PR, and reports the result to GitHub as a commit status.
// Needs: Docker on the agent, the Docker Pipeline plugin; the TAP plugin is optional (results are archived anyway).
// The work is in ci/run_tests.sh, which runs the same way by hand.
//
// Each build runs twice, on Debian bookworm (Python 3.11) and trixie (Python 3.13).
// The report acceptance (minutes) runs nightly on master, or on any build with RUN_REPORT ticked.
// The Usage pages (#172) are checked and built on every build, and archived with the results.

pipeline {
    agent none

    options {
        timestamps()
        timeout(time: 60, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '30'))
    }

    parameters {
        booleanParam(name: 'RUN_REPORT', defaultValue: false,
                     description: 'Also build the PDF report from the test workbook (tests/acceptance_report.sh)')
    }

    triggers {
        cron(env.BRANCH_NAME == 'master' ? 'H 3 * * *' : '')
    }

    stages {
        stage('Test') {
            matrix {
                axes {
                    axis {
                        name 'DEBIAN_RELEASE'
                        values 'bookworm', 'trixie'
                    }
                }

                agent {
                    dockerfile {
                        filename 'ci/Dockerfile'
                        dir 'ci'
                        additionalBuildArgs "--build-arg DEBIAN_RELEASE=${DEBIAN_RELEASE}"
                    }
                }

                stages {
                    stage('Version tags') {
                        steps {
                            // garden's version comes from git describe, which needs the tags
                            sh 'git fetch --tags --force --quiet || echo "no tags fetched; the version will say so"'
                            sh 'git describe --tags --always'
                            sh 'rm -rf ci-results .venv-ci .venv-ci-plain'   // fresh results and virtualenvs each build
                        }
                    }

                    stage('Unit tests, no LibreOffice') {
                        steps {
                            sh 'ci/run_tests.sh unit-plain'
                        }
                    }

                    stage('Unit tests') {
                        steps {
                            sh 'ci/run_tests.sh unit'
                        }
                    }

                    stage('Acceptance tests') {
                        steps {
                            sh 'ci/run_tests.sh acceptance'
                        }
                    }

                    stage('Usage pages') {
                        // #172: the pages must match --help and their templates; then they are built afresh for
                        // this Debian's Python and this version, and archived (ci-results/docs/) for packaging
                        steps {
                            sh 'ci/run_tests.sh docs'
                        }
                    }

                    stage('Coverage') {
                        // #253: both suites again under coverage.py, on trixie only (one report is enough);
                        // ci-results/coverage/ holds report.txt, total.txt and the HTML pages, archived below
                        when {
                            expression { env.DEBIAN_RELEASE == 'trixie' }
                        }
                        steps {
                            sh 'ci/run_tests.sh coverage'
                        }
                    }

                    stage('Report acceptance') {
                        when {
                            anyOf {
                                expression { params.RUN_REPORT }
                                triggeredBy 'TimerTrigger'
                            }
                        }
                        steps {
                            sh 'ci/run_tests.sh report'
                        }
                    }
                }

                post {
                    always {
                        archiveArtifacts artifacts: 'ci-results/**', allowEmptyArchive: true
                        script {
                            publishTap()
                        }
                    }
                }
            }
        }
    }
}

// Publish the TAP results when the TAP plugin is installed; carry on without it.
def publishTap() {
    try {
        step([$class: 'TapPublisher', testResults: 'ci-results/*.tap',
              failIfNoResults: false, planRequired: true, verbose: false])
    } catch (error) {
        echo "TAP plugin not available (${error.class.simpleName}); the results are in the archived ci-results/"
    }
}
