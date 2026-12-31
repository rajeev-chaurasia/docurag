EMULATOR = AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_REGION=us-east-1 \
	aws --endpoint-url http://localhost:4566
PROCESSING = $(EMULATOR) opensearch describe-domain --domain-name docurag \
	--query DomainStatus.Processing

# The emulator keeps everything in memory, so each one gets its own state file.
STATE = -state=emulator-$$(docker compose ps -q floci | cut -c1-12).tfstate

.PHONY: up build deploy pages test ui compare gate load strategies check down aws-plan aws-up aws-down

# Terraform waits ten minutes before it first looks at a search domain it creates, so
# the domain is created here and imported.
up:
	docker compose up -d --wait
	terraform -chdir=infra init -input=false
	$(EMULATOR) opensearch create-domain --domain-name docurag \
		--engine-version OpenSearch_3.5 \
		--cluster-config InstanceType=t3.small.search,InstanceCount=1 \
		--ebs-options EBSEnabled=true,VolumeType=gp3,VolumeSize=10 >/dev/null
	for i in $$(seq 60); do [ "$$($(PROCESSING))" = false ] && break; sleep 2; done
	terraform -chdir=infra import -input=false $(STATE) aws_opensearch_domain.pages docurag
	$(MAKE) deploy

build:
	mkdir -p infra/build/package
	uv pip install -q --target infra/build/package --no-deps --only-binary :all: \
		--python-platform aarch64-manylinux2014 --python-version 3.13 -r src/requirements.txt
	cp src/*.py infra/build/package/

deploy: build
	terraform -chdir=infra apply -input=false -auto-approve $(STATE)

pages:
	uv run data/fetch.py
	uv run data/load.py

test:
	uv run pytest -q

ui:
	npm --prefix web ci --silent
	uv run web/pages.py
	npm --prefix web run build
	AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_ENDPOINT_URL=http://localhost:4566 \
		SERVICE_REGION=us-east-1 ACCOUNT=000000000000 \
		API_URL=$$(terraform -chdir=infra output $(STATE) -raw api_url) \
		npm --prefix web run preview -- --port 8100 --strictPort

compare:
	uv run eval/run.py compare --set compare

# Fails if the version the service uses does worse than the saved run.
gate:
	uv run eval/run.py gate --set compare --versions quote-after --against compare

load:
	uv run load/run.py

strategies:
	uv run eval/strategies.py

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest -q tests/test_grounding.py tests/test_passages.py tests/test_score.py tests/test_failures.py tests/test_models.py
	ruby script/check_prose.rb

down:
	docker compose down

# Real AWS, using a CLI profile: make aws-plan PROFILE=name.
AWS = -input=false -state=aws.tfstate -var aws_profile=$(or $(PROFILE),$(error set PROFILE)) \
	-var vercel_team=$(VERCEL_TEAM) -var questions_per_day=$(or $(PER_DAY),1000)

aws-plan: build
	terraform -chdir=infra plan $(AWS)

aws-up: build
	terraform -chdir=infra apply $(AWS)

aws-down:
	terraform -chdir=infra destroy $(AWS)
