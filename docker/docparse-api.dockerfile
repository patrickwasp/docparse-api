FROM jbarlow83/ocrmypdf:v17.3.0

RUN apt-get update && apt-get install -y --no-install-recommends \
    poppler-utils \
    tesseract-ocr-all \
    libreoffice \
    curl \
    && curl -fsSL https://deb.nodesource.com/setup_lts.x | bash - \
    && apt-get install -y nodejs \
    && rm -rf /var/lib/apt/lists/*

# Copy pinned npm manifest and lock file, then install with npm ci for
# reproducible builds. The local prefix keeps the binary on PATH via ENV.
COPY npm/package.json npm/package-lock.json /srv/npm/
RUN cd /srv/npm && npm ci

ENV PATH="/srv/npm/node_modules/.bin:${PATH}"

RUN curl -sSL https://bootstrap.pypa.io/get-pip.py | /app/.venv/bin/python -

# The base image installs ocrmypdf as an editable dev install, adding /app/src
# to sys.path via a .pth file, which would cause pytest to collect the base
# image's own test suite. Reinstall from source to get a proper wheel install,
# then remove the .pth file so /app/src is not on sys.path at runtime.
RUN /app/.venv/bin/pip install --no-deps /app \
    && rm -f /app/.venv/lib/python3.13/site-packages/_ocrmypdf.pth

COPY app/requirements.txt /tmp/requirements.txt
RUN /app/.venv/bin/pip install --requirement /tmp/requirements.txt

COPY app/ /srv/docparse/
COPY docs/ /srv/docparse/docs/

WORKDIR /srv/docparse

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

ENTRYPOINT []
CMD ["/app/.venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]