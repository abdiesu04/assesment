# The task image. Everything the agent and the verifier need is baked in here:
# there is no network at runtime, and nothing is fetched after the build.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=0 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    LC_ALL=C.UTF-8 \
    LANG=C.UTF-8

# pytest is used by the sealed verifier to report one case per graded check. The
# build tolerates a sealed build network: the verifier falls back to running the
# grader directly, which reports the same result.
RUN pip install --no-cache-dir "pytest==8.3.4" \
    || echo "WARNING: pytest is unavailable; the verifier will use its fallback path"

WORKDIR /app
COPY . /app

# Fail the build rather than the task if the shipped corpus is malformed, and warm
# the bytecode cache so the first timed run does not pay for compilation.
# Written without a heredoc on purpose: heredocs in a Dockerfile need BuildKit, and
# a builder without it parses their body as instructions and fails the build.
RUN python3 -c "import glob, json; paths = sorted(glob.glob('/app/examples/**/*.json', recursive=True)); [json.load(open(path, encoding='utf-8')) for path in paths]; print('examples: %d JSON documents parsed' % len(paths))"
RUN python3 -m compileall -q /app/depsolve /app/public_tools /app/tests_public
RUN if python3 -m depsolve >/dev/null 2>&1; then \
        echo "the skeleton must not exit 0; the starting state has to score nothing" >&2; \
        exit 1; \
    fi

CMD ["/bin/bash"]
