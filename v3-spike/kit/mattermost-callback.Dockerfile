# Build from repository root with a resolved Python base digest.
ARG PYTHON_BASE
FROM ${PYTHON_BASE}
ARG SOURCE_SHA
LABEL org.opencontainers.image.revision="${SOURCE_SHA}" io.aiops.scope="MATTERMOST_SYNTHETIC_LAB_CALLBACK_ONLY"
COPY --chown=1000:1000 v3-spike/kit/mattermost-native-callback.py /lab/mattermost-native-callback.py
COPY --chown=1000:1000 v3-spike/vertical/mattermost_demo.py v3-spike/vertical/copilot_context.py v3-spike/vertical/analyst_critic.py v3-spike/vertical/evidence_retrieval.py v3-spike/vertical/document_retrieval.py /vertical/
USER 1000:1000
ENTRYPOINT ["python","-B","/lab/mattermost-native-callback.py"]
