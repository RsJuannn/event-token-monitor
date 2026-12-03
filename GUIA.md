# Guía: MemeRadar en GitHub Actions

Cada 5 minutos GitHub corre `run_once.py`: trae eventos, busca tokens nuevos, chequea riesgo, avisa por Telegram y termina. El estado (tokens ya alertados) se guarda en `data/state.json`, que el workflow commitea solo cuando cambia. `docs/alerts.json` alimenta la página de GitHub Pages.

> **Repo público o privado.** Con cron cada 5 min son ~8.600 corridas al mes, de ~1 min cada una.
> - **Público:** minutos de Actions ilimitados y gratis, y GitHub Pages gratis. Las alertas (nombre del token, evento, riesgo) quedan visibles para cualquiera. Los Secrets NO se ven nunca.
> - **Privado:** el plan gratis da 2.000 min/mes, se agotan en ~7 días. Pages en repos privados requiere plan pago.
>
> Recomendado: **público** (no hay claves en el repo, solo datos públicos de tokens).

## 1. Revocar el token viejo y sacar uno nuevo
El token se pegó en un chat, así que conviene cambiarlo.
1. En Telegram, abrí **@BotFather** → `/mybots` → MemeRadarJuanBot → **API Token** → **Revoke current token**.
2. Copiá el token nuevo. No lo pegues en ningún chat; solo en GitHub (paso 4).

## 2. Crear el repo en GitHub
1. Entrá a https://github.com/new
2. Nombre: `meme-radar`. Elegí **Public**. **No** marques "Add README", ni .gitignore, ni licencia (ya tenés los tuyos).
3. **Create repository**.

## 3. Subir el proyecto
En PowerShell, dentro de la carpeta del proyecto (reemplazá `TU_USUARIO`):

```powershell
git init -b main
git add .
git status
```

Revisá que en la lista **NO aparezca `.env`** (si aparece, frená y avisame). Después:

```powershell
git commit -m "MemeRadar en GitHub Actions"
git remote add origin https://github.com/TU_USUARIO/meme-radar.git
git push -u origin main
```

## 4. Cargar los Secrets
En el repo: **Settings → Secrets and variables → Actions → New repository secret**. Creá:

| Nombre | Valor |
|---|---|
| `TELEGRAM_TOKEN` | el token nuevo de BotFather |
| `TELEGRAM_CHAT_ID` | tu chat ID (el número que te mostró @userinfobot) |
| `FOOTBALL_DATA_KEY` | *(opcional)* tu clave de football-data.org |

## 5. Dar permiso de escritura al workflow
**Settings → Actions → General → Workflow permissions** → **Read and write permissions** → Save.
(Es para que pueda commitear `data/state.json`.)

## 6. Probarlo a mano
1. Pestaña **Actions** → workflow **monitor** → **Run workflow** → Run.
2. Esperá ~1-2 minutos y abrí la corrida: debe terminar en verde. Si hay tokens que coinciden, te llegan alertas a Telegram.
3. Verificá que apareció un commit "estado: actualización automática" (solo si hubo cambios).

## 7. Activar la página (opcional)
**Settings → Pages** → Source: **Deploy from a branch** → Branch `main` / carpeta `/docs` → Save.
En un minuto queda en `https://TU_USUARIO.github.io/meme-radar/`.

## Cosas a tener en cuenta
- **Demoras:** el cron de GitHub no es exacto; a veces corre con 5-15 min de retraso.
- **Inactividad:** GitHub pausa los workflows programados tras 60 días sin actividad en el repo. Los commits automáticos del estado cuentan como actividad, pero si pasa, reactivalo desde la pestaña Actions.
- **Fallas:** si una fuente falla 3 pasadas seguidas, te avisa por Telegram. Si una corrida entera falla, GitHub te manda un email.
- **Prueba local sin enviar nada:** `DRY_RUN=1 python run_once.py` (imprime los mensajes y no guarda estado).
