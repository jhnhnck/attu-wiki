variable "WIKI_VERSION" {
  default = "local"
}

variable "CI_COMMIT_SHA" {
  default = "local"
}

group "default" {
  targets = ["web", "scheduler", "links"]
}

target "base" {
  context = "."
  labels = {
    "org.opencontainers.image.revision" = CI_COMMIT_SHA
    "org.opencontainers.image.version" = WIKI_VERSION
  }
}

target "wiki" {
  inherits = ["base"]
  dockerfile = "mediawiki.Dockerfile"
  no-cache-filter = ["novawebhook"]
}

target "web" {
  inherits = ["wiki"]
  target = "mediawiki"
  tags = ["attu-ci-web:${CI_COMMIT_SHA}"]
}

target "scheduler" {
  inherits = ["wiki"]
  target = "scheduler"
  tags = ["attu-ci-scheduler:${CI_COMMIT_SHA}"]
}

target "links" {
  inherits = ["base"]
  dockerfile = "link_app/Dockerfile"
  tags = ["attu-ci-links:${CI_COMMIT_SHA}"]
}
