import streamlit as st
import os
import io
import pickle
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from azure.storage.blob import BlobServiceClient

SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
FOLDER_ID = '16fr0N4T7EcDo8s7eTDCEsg-poG6Be_PU'
CONTAINER_NAME = 'aluno-cristiano'
AZURE_CONN = (
    'BlobEndpoint=https://stodsm6p2.blob.core.windows.net/;'
    'QueueEndpoint=https://stodsm6p2.queue.core.windows.net/;'
    'FileEndpoint=https://stodsm6p2.file.core.windows.net/;'
    'TableEndpoint=https://stodsm6p2.table.core.windows.net/;'
    'SharedAccessSignature=sv=2026-02-06&ss=b&srt=sco&sp=rwdlaciytfx'
    '&se=2026-06-08T20:41:40Z&st=2026-05-25T12:26:40Z&spr=https,http'
    '&sig=4ZaFti31frOhQfvDnNOlFPaad%2FgAjEeDiiGS8AlxJfU%3D'
)

st.set_page_config(page_title="Palmeiras File Migrator", page_icon="🟢", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Oswald:wght@400;600;700&family=Open+Sans:wght@400;600&display=swap');
html, body, [class*="css"] { font-family: 'Open Sans', sans-serif; background-color: #0a1f0a; color: #f0f0f0; }
.hero { background: linear-gradient(135deg, #006437 0%, #004d29 40%, #00311a 100%); border: 3px solid #c8a400; border-radius: 12px; padding: 28px 32px; margin-bottom: 28px; text-align: center; box-shadow: 0 0 30px rgba(200,164,0,0.3); }
.hero h1 { font-family: 'Oswald', sans-serif; font-size: 2.6rem; font-weight: 700; color: #ffffff; letter-spacing: 2px; margin: 0; }
.hero .subtitle { font-family: 'Oswald', sans-serif; color: #c8a400; font-size: 1.1rem; letter-spacing: 4px; margin-top: 6px; }
.parmalat-badge { background: #ffffff; color: #006437; font-family: 'Oswald', sans-serif; font-weight: 700; font-size: 0.85rem; padding: 3px 12px; border-radius: 20px; display: inline-block; margin-top: 10px; letter-spacing: 2px; }
.section-card { background: linear-gradient(180deg, #0d2d0d 0%, #071a07 100%); border: 1px solid #1a5c1a; border-left: 4px solid #c8a400; border-radius: 8px; padding: 20px 24px; margin-bottom: 16px; }
.section-title { font-family: 'Oswald', sans-serif; color: #c8a400; font-size: 1.2rem; font-weight: 600; letter-spacing: 1px; margin-bottom: 12px; text-transform: uppercase; }
.stButton > button { background: linear-gradient(135deg, #006437, #004d29) !important; color: white !important; border: 2px solid #c8a400 !important; border-radius: 6px !important; font-family: 'Oswald', sans-serif !important; font-size: 1rem !important; font-weight: 600 !important; letter-spacing: 1px !important; padding: 10px 24px !important; text-transform: uppercase !important; }
.stButton > button:hover { background: linear-gradient(135deg, #c8a400, #a88a00) !important; color: #003320 !important; }
.status-ok { background: rgba(0,100,55,0.3); border: 1px solid #006437; border-radius: 6px; padding: 8px 14px; margin: 4px 0; color: #7dff9e; }
.status-err { background: rgba(180,0,0,0.2); border: 1px solid #8b0000; border-radius: 6px; padding: 8px 14px; margin: 4px 0; color: #ff8080; }
.status-info { background: rgba(200,164,0,0.1); border: 1px solid #c8a400; border-radius: 6px; padding: 8px 14px; margin: 4px 0; color: #e8d060; }
.file-row { display: flex; justify-content: space-between; align-items: center; background: rgba(0,80,40,0.2); border: 1px solid #1a5c1a; border-radius: 5px; padding: 8px 14px; margin: 3px 0; font-size: 0.88rem; }
.file-name { color: #d0f0d0; }
.file-type { color: #c8a400; font-size: 0.78rem; }
.scoreboard { background: linear-gradient(135deg, #006437, #003320); border: 2px solid #c8a400; border-radius: 10px; padding: 16px; text-align: center; margin: 8px 0; }
.score-number { font-family: 'Oswald', sans-serif; font-size: 2.8rem; font-weight: 700; color: #c8a400; line-height: 1; }
.score-label { font-size: 0.8rem; color: #a0c0a0; text-transform: uppercase; letter-spacing: 1px; }
.palm-divider { border: none; border-top: 2px solid #c8a400; margin: 20px 0; opacity: 0.4; }
</style>
""", unsafe_allow_html=True)

def get_drive_service():
    creds = None
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as f:
            creds = pickle.load(f)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.pickle', 'wb') as f:
            pickle.dump(creds, f)
    return build('drive', 'v3', credentials=creds)

def listar_arquivos_drive(service, folder_id):
    results = service.files().list(
        q=f"'{folder_id}' in parents and trashed=false",
        fields="files(id, name, mimeType, size)"
    ).execute()
    return results.get('files', [])

def listar_blobs(container_client):
    return list(container_client.list_blobs())

def migrar_arquivos(service, container_client, arquivos, log_area):
    sucesso, erro = 0, 0
    for arq in arquivos:
        nome = arq['name']
        mime = arq['mimeType']
        if mime.startswith('application/vnd.google-apps'):
            log_area.markdown(f'<div class="status-info">⚠️ {nome} — formato Google (ignorado)</div>', unsafe_allow_html=True)
            continue
        try:
            req = service.files().get_media(fileId=arq['id'])
            buf = io.BytesIO()
            dl = MediaIoBaseDownload(buf, req)
            done = False
            while not done:
                _, done = dl.next_chunk()
            buf.seek(0)
            container_client.upload_blob(name=nome, data=buf, overwrite=True)
            log_area.markdown(f'<div class="status-ok">✅ {nome} — transferido com sucesso</div>', unsafe_allow_html=True)
            sucesso += 1
        except Exception as e:
            log_area.markdown(f'<div class="status-err">❌ {nome} — erro: {e}</div>', unsafe_allow_html=True)
            erro += 1
    return sucesso, erro

st.markdown('<div class="hero"><h1>⚽ PALMEIRAS FILE MIGRATOR</h1><div class="subtitle">Google Drive → Azure Blob Storage</div><div class="parmalat-badge">🏆 CAMPEÃO BRASILEIRO 1993 · ERA PARMALAT</div></div>', unsafe_allow_html=True)

col1, col2 = st.columns(2)

with col1:
    st.markdown('<div class="section-card"><div class="section-title">📂 Origem — Google Drive</div>', unsafe_allow_html=True)
    if st.button("🔍 Listar arquivos no Drive", key="btn_drive"):
        with st.spinner("Conectando ao Google Drive..."):
            try:
                service = get_drive_service()
                arquivos = listar_arquivos_drive(service, FOLDER_ID)
                st.session_state['drive_files'] = arquivos
                st.session_state['drive_service'] = service
                st.success(f"✅ {len(arquivos)} arquivo(s) encontrado(s)")
            except Exception as e:
                st.error(f"❌ Erro: {e}")
    if 'drive_files' in st.session_state:
        for f in st.session_state['drive_files']:
            size = f.get('size', '—')
            size_str = f"{int(size):,} bytes" if size != '—' else '—'
            st.markdown(f'<div class="file-row"><span class="file-name">📄 {f["name"]}</span><span class="file-type">{size_str}</span></div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

with col2:
    st.markdown('<div class="section-card"><div class="section-title">☁️ Destino — Azure Blob Storage</div>', unsafe_allow_html=True)
    if st.button("🔍 Listar blobs no Azure", key="btn_blob"):
        with st.spinner("Conectando ao Azure..."):
            try:
                blob_client = BlobServiceClient.from_connection_string(AZURE_CONN)
                container_client = blob_client.get_container_client(CONTAINER_NAME)
                blobs = listar_blobs(container_client)
                st.session_state['blobs'] = blobs
                st.session_state['container_client'] = container_client
                st.success(f"✅ {len(blobs)} blob(s) no container")
            except Exception as e:
                st.error(f"❌ Erro: {e}")
    if 'blobs' in st.session_state:
        for b in st.session_state['blobs']:
            size_str = f"{b.size:,} bytes" if b.size else '—'
            st.markdown(f'<div class="file-row"><span class="file-name">🗄️ {b.name}</span><span class="file-type">{size_str}</span></div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

st.markdown('<hr class="palm-divider">', unsafe_allow_html=True)
st.markdown('<div class="section-card"><div class="section-title">🚀 Migração de Arquivos</div>', unsafe_allow_html=True)

if st.button("⚽ INICIAR MIGRAÇÃO — VAMOS PALMEIRAS!", key="btn_migrar"):
    if 'drive_service' not in st.session_state or 'container_client' not in st.session_state:
        st.warning("⚠️ Clique em Listar nos dois painéis antes de migrar!")
    elif not st.session_state.get('drive_files'):
        st.warning("⚠️ Nenhum arquivo no Drive para migrar!")
    else:
        log_area = st.container()
        with st.spinner("Migrando... 🟢"):
            sucesso, erro = migrar_arquivos(
                st.session_state['drive_service'],
                st.session_state['container_client'],
                st.session_state['drive_files'],
                log_area
            )
        st.markdown('<hr class="palm-divider">', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(f'<div class="scoreboard"><div class="score-number">{sucesso}</div><div class="score-label">✅ Sucesso</div></div>', unsafe_allow_html=True)
        with c2:
            st.markdown(f'<div class="scoreboard"><div class="score-number">{erro}</div><div class="score-label">❌ Erros</div></div>', unsafe_allow_html=True)
        with c3:
            st.markdown(f'<div class="scoreboard"><div class="score-number">{sucesso+erro}</div><div class="score-label">📦 Total</div></div>', unsafe_allow_html=True)
        if erro == 0 and sucesso > 0:
            st.success("🏆 MIGRAÇÃO COMPLETA! AVANTI PALESTRA!")

st.markdown('</div>', unsafe_allow_html=True)
st.markdown('<div style="text-align:center;margin-top:32px;color:#2a6a2a;font-size:0.8rem;font-family:Oswald,sans-serif;letter-spacing:2px;">🟢 SOCIEDADE ESPORTIVA PALMEIRAS · ERA PARMALAT 1993 · AVANTI PALESTRA! 🟢</div>', unsafe_allow_html=True)
