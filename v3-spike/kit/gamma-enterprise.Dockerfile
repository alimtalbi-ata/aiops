FROM python:3.13-slim
WORKDIR /lab
COPY v3-spike/vertical /lab/vertical
COPY v3-spike/kit/gamma-container.py /lab/gamma-container.py
# Existing readback contracts only; no Policy or Worker service entrypoint.
COPY app/policy/lab_admission_journal.py app/policy/lab_autonomy.py /lab/contracts/policy/
COPY app/worker/v3_autonomous_contract.py /lab/contracts/worker/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/lab/vertical:/lab/contracts
RUN mkdir /audit && chown 1000:1000 /audit && chmod 0700 /audit
USER 1000:1000
# Fail the image build if the historical reader cannot import its actual contracts.
RUN python -c 'from enterprise_proxy_gamma_history import deployment_catalog; from worker.v3_autonomous_contract import match; from policy.lab_admission_journal import AdmissionJournal'
RUN python -c 'from n8n_gamma_referral import project; from n8n_guarded_evidence import N8nEvidenceReadback; from n8n_dossier_page import render_page; render_page("RUN-0123456789ABCDEF")'
EXPOSE 18080
ENTRYPOINT ["python","/lab/gamma-container.py"]
