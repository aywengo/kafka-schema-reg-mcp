# Use a more recent base image with latest security patches
FROM python:3.14-slim-bookworm AS builder

# Build arguments for metadata and multi-platform support
ARG BUILDPLATFORM
ARG TARGETPLATFORM
ARG TARGETOS
ARG TARGETARCH
ARG VERSION="dev"
ARG BUILD_DATE
ARG VCS_REF

# Log build platform information
RUN echo "Building on $BUILDPLATFORM for $TARGETPLATFORM"

# Update package lists and upgrade all packages to latest versions to patch vulnerabilities
RUN apt-get update && apt-get upgrade -y && apt-get install -y \
    # Only install what we absolutely need for building
    gcc \
    build-essential \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# Copy requirements and install Python dependencies in builder stage.
# safety and pip-audit stay in requirements.txt for CI audits, but not in the
# image. safety 3.8.1 requires filelock<4, and filelock 3.32.7 is
# CVE-2026-112940 (HIGH, arbitrary file overwrite; fixed in 4.2.1). pip-audit
# pulls the same filelock through cachecontrol's filecache extra. Neither tool
# runs in the server (#195).
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade "pip>=25.0" "setuptools>=78.1.1" wheel && \
    grep -Ev '^(safety|pip-audit)([<>=!~]=|[<>]|\[|$)' requirements.txt > /tmp/requirements-runtime.txt && \
    pip install --no-cache-dir -r /tmp/requirements-runtime.txt && \
    rm /tmp/requirements-runtime.txt && \
    python -c "import importlib.util,sys; sys.exit('CVE-2026-112940: do not ship filelock; pin filelock>=4.2.1 if a runtime dependency needs it' if importlib.util.find_spec('filelock') else 0)"

# Production stage with minimal attack surface
FROM python:3.14-slim-bookworm AS production

# Build arguments for metadata and multi-platform support
ARG BUILDPLATFORM
ARG TARGETPLATFORM  
ARG TARGETOS
ARG TARGETARCH
ARG VERSION="dev"
ARG BUILD_DATE
ARG VCS_REF
ARG MCP_EDITION_DEFAULT="viewer"

# Log production platform information
RUN echo "Production stage on $BUILDPLATFORM for $TARGETPLATFORM ($TARGETARCH)"

# The edition is baked in as a default; operators override it with MCP_EDITION.
ENV MCP_EDITION_DEFAULT=${MCP_EDITION_DEFAULT}

# Metadata
LABEL org.opencontainers.image.title="Kafka Schema Registry MCP Server" \
      org.opencontainers.image.description="True MCP server for Kafka Schema Registry with 50+ tools, OAuth authentication, remote deployment support, context management, elicitation capability, resource linking, smart defaults, and Claude Desktop integration" \
      org.opencontainers.image.version="$VERSION" \
      org.opencontainers.image.created="$BUILD_DATE" \
      org.opencontainers.image.revision="$VCS_REF" \
      org.opencontainers.image.vendor="aywengo" \
      org.opencontainers.image.source="https://github.com/aywengo/kafka-schema-reg-mcp" \
      org.opencontainers.image.url="https://github.com/aywengo/kafka-schema-reg-mcp" \
      org.opencontainers.image.documentation="https://github.com/aywengo/kafka-schema-reg-mcp#readme"

# Critical security updates - update all packages to get latest patches.
# This ensures we have the latest security fixes for glibc and other system packages.
# zlib1g: CVE-2026-85091 (HIGH, heap overflow after a failed gzwrite) and
# CVE-2026-27171 (MEDIUM, crc32_combine denial of service). Debian LTS
# DLA-4951-1, fixed in 1:1.2.13.dfsg-1+deb12u1 on bookworm-security. The
# version check fails the build when that patch is absent, so a cached
# apt layer cannot keep shipping 1:1.2.13.dfsg-1.
RUN apt-get update && \
    apt-get upgrade -y && \
    apt-get dist-upgrade -y && \
    # Remove unnecessary packages to reduce attack surface
    apt-get autoremove -y \
        # Remove packages that are sources of vulnerabilities and not needed
        perl \
        perl-base \
        perl-modules-5.36 \
        # Remove ncurses packages if not needed (they cause CVE-2023-50495)
        libncursesw6 \
        libtinfo6 \
        ncurses-base \
        ncurses-bin \
    || true && \
    dpkg --compare-versions "$(dpkg-query -W zlib1g | cut -f2)" ge "1:1.2.13.dfsg-1+deb12u1" && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/* && \
    find /var/log -type f -exec truncate -s 0 {} \;

# Create non-root user for security (before copying files).
# Pin uid/gid 999 so the Helm chart can match them without guessing.
RUN groupadd -r -g 999 mcp && useradd -r -u 999 -g mcp -d /app -s /bin/bash mcp

# Set working directory and ensure proper ownership
WORKDIR /app
RUN chown -R mcp:mcp /app

# Copy Python packages from builder stage
COPY --from=builder /usr/local/lib/python3.14/site-packages /usr/local/lib/python3.14/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Remove pip/setuptools/wheel from runtime image (not needed; pip vendors msgpack 1.1.2)
RUN rm -rf /usr/local/lib/python3.14/site-packages/pip* \
    /usr/local/lib/python3.14/site-packages/setuptools* \
    /usr/local/lib/python3.14/site-packages/wheel* \
    && rm -f /usr/local/bin/pip /usr/local/bin/pip3 /usr/local/bin/pip3.14 2>/dev/null || true

# Copy core application modules with proper ownership
COPY --chown=mcp:mcp _version.py .
COPY --chown=mcp:mcp protocol_version.py .
COPY --chown=mcp:mcp edition.py .
COPY --chown=mcp:mcp tool_catalog.py .
COPY --chown=mcp:mcp tool_profile.py .
COPY --chown=mcp:mcp edition_gate.py .
COPY --chown=mcp:mcp mrtr.py .
COPY --chown=mcp:mcp oauth_provider.py .
COPY --chown=mcp:mcp schema_registry_common.py .
COPY --chown=mcp:mcp schema_definitions.py .
COPY --chown=mcp:mcp schema_validation.py .
COPY --chown=mcp:mcp core_registry_tools.py .
COPY --chown=mcp:mcp batch_operations.py .
COPY --chown=mcp:mcp statistics_tools.py .
COPY --chown=mcp:mcp registry_insights.py .
COPY --chown=mcp:mcp export_tools.py .
COPY --chown=mcp:mcp comparison_tools.py .
COPY --chown=mcp:mcp migration_tools.py .
COPY --chown=mcp:mcp restore.py .
COPY --chown=mcp:mcp registry_management_tools.py .
COPY --chown=mcp:mcp mcp_prompts.py .

# Copy elicitation modules (MCP 2025-06-18 interactive workflows)
COPY --chown=mcp:mcp elicitation.py .
COPY --chown=mcp:mcp elicitation_mcp_integration.py .
COPY --chown=mcp:mcp interactive_tools.py .
COPY --chown=mcp:mcp elicitation_enhancements.py .

# Copy multi-step elicitation modules (Issue #73 - complex workflow orchestration)
COPY --chown=mcp:mcp multi_step_elicitation.py .
COPY --chown=mcp:mcp workflow_definitions.py .
COPY --chown=mcp:mcp dr_planning.py .
COPY --chown=mcp:mcp workflow_mcp_integration.py .

# Copy NEW resource linking modules (MCP 2025-06-18 resource linking)
COPY --chown=mcp:mcp resource_linking.py .

# Copy smart defaults modules (Issue #75 - intelligent form pre-population)
COPY --chown=mcp:mcp smart_defaults.py .
COPY --chown=mcp:mcp smart_defaults_integration.py .
COPY --chown=mcp:mcp smart_defaults_config.py .
COPY --chown=mcp:mcp smart_defaults_init.py .

# Copy schema evolution helpers
COPY --chown=mcp:mcp schema_evolution_helpers.py .

# Copy bulk operations wizard (Issue #74 - admin task automation)
COPY --chown=mcp:mcp bulk_operations_wizard.py .
COPY --chown=mcp:mcp bulk_operations_mcp_integration.py .

# Per-resource SEP-2549 cache hints (v3.1 M4). Imported at server startup.
COPY --chown=mcp:mcp cache_hints.py .

# Fleet front router (v3.1 M3). Imported at server startup.
COPY --chown=mcp:mcp fleet.py .

# Agent Skills over MCP (SEP-2640 / v3.3). Imported at server startup.
COPY --chown=mcp:mcp skills_catalog.py .
COPY --chown=mcp:mcp skills ./skills

# W3C traceparent continuation (#201). Imported at server startup.
COPY --chown=mcp:mcp tracing.py .

# Copy main server files
COPY --chown=mcp:mcp kafka_schema_registry_unified_mcp.py .
COPY --chown=mcp:mcp remote-mcp-server.py .

# Additional security hardening
RUN chmod -R 750 /app && \
    chmod 550 /app/*.py

# Switch to non-root user
USER mcp

# Security: Set restrictive umask for any files created at runtime
RUN umask 077

# Add health check for MCP server (checks if Python process can import main module)
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import kafka_schema_registry_unified_mcp; print('MCP server healthy')" || exit 1

# Security: Set environment variables for better security
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Security: Disable Python hash randomization for reproducible builds
    PYTHONHASHSEED=random \
    # Security: Restrict Python path
    PYTHONPATH=/app

# Security: Expose only the necessary port
EXPOSE 8000

# Command to run the MCP server
CMD ["python", "kafka_schema_registry_unified_mcp.py"]
