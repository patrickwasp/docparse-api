FROM docparse-api:1.0

WORKDIR /srv/docparse

ENTRYPOINT ["/bin/bash", "-c"]
CMD ["pytest tests/ -v"]
