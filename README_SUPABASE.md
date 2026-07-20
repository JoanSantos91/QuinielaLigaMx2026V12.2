# Quiniela Joan Santos · Apertura 2026 en Supabase

## 1. Crear las tablas
1. Abre tu proyecto en Supabase.
2. Menú izquierdo: **SQL Editor**.
3. Presiona **New query**.
4. Abre `supabase_schema.sql`, copia todo y pégalo en el editor.
5. Presiona **Run** una sola vez.
6. Debe aparecer `Success. No rows returned`.
7. En **Table Editor** verifica que existan: `users`, `rounds`, `matches`, `predictions`, `survivor_picks`, `settings`, `champion_eligible` y `champion_picks`.

## 2. Copiar la conexión correcta
1. En Supabase presiona **Connect** en la parte superior del proyecto.
2. Selecciona **Transaction pooler** o **Session pooler**. Para Streamlit se recomienda **Session pooler**.
3. Copia el URI de conexión que inicia con `postgresql://`.
4. Sustituye `[YOUR-PASSWORD]` por la contraseña de base de datos que elegiste al crear el proyecto.
5. No publiques ni compartas ese URI.

Ejemplo de formato:

```text
postgresql://postgres.xxxxx:TU_PASSWORD@aws-0-us-west-1.pooler.supabase.com:5432/postgres
```

## 3. Guardar el secreto en Streamlit
En Streamlit Community Cloud:
1. Abre la aplicación.
2. **Manage app → Settings → Secrets**.
3. Pega:

```toml
SUPABASE_DATABASE_URL = "postgresql://postgres.xxxxx:TU_PASSWORD@...:5432/postgres"
```

4. Presiona **Save**.

## 4. Publicar
Sube a GitHub todos los archivos de esta carpeta, excepto cualquier archivo que contenga tu contraseña. Despliega `app.py` en Streamlit Community Cloud.

La primera vez que la app inicia, carga automáticamente:
- Administrador `ADMIN`, PIN `5866`.
- Los 18 participantes y sus PIN.
- Las 17 jornadas del Apertura 2026.
- Todos los partidos del calendario incluido.

No borra pronósticos ni resultados existentes en Supabase cuando reinicia.

## 5. Prueba de persistencia
1. Activa Jornada 1 como administrador.
2. Captura un pronóstico de prueba.
3. Reinicia la app desde Streamlit.
4. Vuelve a entrar y comprueba que el pronóstico siga guardado.

## Seguridad
- Nunca subas la URL completa de PostgreSQL a GitHub.
- Nunca compartas la contraseña de la base de datos.
- Guarda una copia del ZIP original.
