import base64
import hashlib
import os
import psycopg2
from psycopg2.extras import DictCursor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from schedule_data import PLAYER_PINS, SCHEDULE

APP_NAME = "Quiniela Joan Santos"
ASSETS = Path(__file__).with_name("assets")
TZ = ZoneInfo("America/Mexico_City")

# El organizador aparece primero, como se solicitó.
PLAYERS = [
    ("CAZ", "Joan Santos", "Cruz Azul"),
    ("TOL", "Diego", "Toluca"),
    ("TIG", "Lupe", "Tigres UANL"),
    ("AME", "Oscar", "América"),
    ("CHI", "Pity", "Guadalajara"),
    ("ATL", "Sholko", "Atlante"),
    ("MTY", "José Luis", "Monterrey"),
    ("ATS", "Lugo", "Atlas"),
    ("JUA", "Jorge Ceballos", "Juárez"),
    ("PUE", "Giovanni Román", "Puebla"),
    ("SAN", "José Juan", "Santos Laguna"),
    ("PUM", "Ricky Zazueta", "Pumas UNAM"),
    ("NEC", "Sebastián", "Necaxa"),
    ("QRO", "Juan Antonio", "Querétaro"),
    ("LEO", "Roger", "León"),
    ("TIJ", "Laura", "Tijuana"),
    ("SLP", "Chino Terrazas", "Atlético de San Luis"),
    ("PAC", "Rodolfo Félix", "Pachuca"),
]

TEAM_SHORT = {
    "Atlético de San Luis": "San Luis", "Guadalajara": "Chivas",
    "Pumas UNAM": "Pumas", "Santos Laguna": "Santos", "Tigres UANL": "Tigres",
}
TEAM_SLUG = {
    "Toluca":"toluca", "Tigres UANL":"tigres-uanl", "América":"america", "Guadalajara":"guadalajara",
    "Atlante":"atlante", "Monterrey":"monterrey", "Atlas":"atlas", "Juárez":"juarez", "Puebla":"puebla",
    "Cruz Azul":"cruz-azul", "Santos Laguna":"santos-laguna", "Pumas UNAM":"pumas-unam", "Necaxa":"necaxa",
    "Querétaro":"queretaro", "León":"leon", "Tijuana":"tijuana", "Atlético de San Luis":"atletico-de-san-luis",
    "Pachuca":"pachuca",
}
ALL_TEAMS = sorted({team for games in SCHEDULE.values() for _, home, away in games for team in (home, away)})


def hash_pin(pin: str) -> str:
    return hashlib.sha256(pin.encode("utf-8")).hexdigest()


class DBConnection:
    def __init__(self):
        database_url = st.secrets.get("SUPABASE_DATABASE_URL", os.getenv("SUPABASE_DATABASE_URL", ""))
        if not database_url:
            raise RuntimeError("Falta SUPABASE_DATABASE_URL en los Secrets de Streamlit.")
        self.connection = psycopg2.connect(database_url, sslmode="require")
        self.cursor = self.connection.cursor(cursor_factory=DictCursor)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.connection.rollback()
        else:
            self.connection.commit()
        self.cursor.close()
        self.connection.close()

    @staticmethod
    def _sql(query: str) -> str:
        return query.replace("?", "%s")

    def execute(self, query, params=()):
        self.cursor.execute(self._sql(query), params)
        return self.cursor

    def executemany(self, query, params):
        self.cursor.executemany(self._sql(query), params)
        return self.cursor


def conn():
    return DBConnection()

def now_local() -> datetime:
    return datetime.now(TZ).replace(tzinfo=None)


def team_logo(team: str) -> Path:
    return ASSETS / "team_logos" / f"{TEAM_SLUG.get(team, 'generic')}.png"


def init_db():
    """Verifica la estructura y carga Apertura 2026 sin borrar datos existentes."""
    with conn() as c:
        schema_row = c.execute("SELECT to_regclass('public.users') AS table_name").fetchone()
        if schema_row is None or schema_row[0] is None:
            st.error("La base de Supabase todavía no tiene las tablas. Ejecuta primero supabase_schema.sql en SQL Editor.")
            st.stop()

        c.execute(
            """INSERT INTO users(code,name,team,pin_hash,is_admin) VALUES(%s,%s,%s,%s,1)
               ON CONFLICT(code) DO UPDATE SET name=EXCLUDED.name,team=EXCLUDED.team,pin_hash=EXCLUDED.pin_hash,is_admin=1""",
            ("ADMIN", "Administrador", "", hash_pin("5866")),
        )
        for code, name, team in PLAYERS:
            c.execute(
                """INSERT INTO users(code,name,team,pin_hash,is_admin) VALUES(%s,%s,%s,%s,0)
                   ON CONFLICT(code) DO UPDATE SET name=EXCLUDED.name,team=EXCLUDED.team,pin_hash=EXCLUDED.pin_hash,is_admin=0""",
                (code, name, team, hash_pin(PLAYER_PINS[code])),
            )
        for number, games in SCHEDULE.items():
            deadline = min(datetime.fromisoformat(game[0]) for game in games).isoformat(timespec="minutes")
            c.execute(
                """INSERT INTO rounds(number,name,deadline,is_open,reveal_override) VALUES(%s,%s,%s,0,0)
                   ON CONFLICT(number) DO UPDATE SET name=EXCLUDED.name,deadline=EXCLUDED.deadline""",
                (number, f"Jornada {number}", deadline),
            )
            round_row = c.execute("SELECT id FROM rounds WHERE number=%s", (number,)).fetchone()
            if round_row is None:
                raise RuntimeError(f"No se pudo obtener la Jornada {number} después de crearla.")
            round_id = round_row[0]
            for kickoff, home, away in games:
                c.execute(
                    """INSERT INTO matches(round_id,home_team,away_team,kickoff) VALUES(%s,%s,%s,%s)
                       ON CONFLICT(round_id,home_team,away_team) DO UPDATE SET kickoff=EXCLUDED.kickoff""",
                    (round_id, home, away, kickoff),
                )
        c.execute(
            "INSERT INTO settings(key,value) VALUES('champion_draft_active','0') ON CONFLICT(key) DO NOTHING"
        )

def inject_style():
    st.markdown("""
    <style>
    :root{--mx-green:#00A94F;--mx-pink:#E6007E;--mx-navy:#071426;--mx-blue:#123B68;--mx-bg:#F2F6FB;--mx-card:#FFFFFF;--mx-text:#101828;--mx-muted:#667085;--mx-border:#D7E0EA}
    .stApp{background:linear-gradient(180deg,#eef4fa 0,#f8fafc 280px);color:var(--mx-text)}
    [data-testid="stHeader"]{background:rgba(242,246,251,.92);backdrop-filter:blur(10px)}
    .block-container{max-width:1160px;padding-top:.7rem;padding-bottom:4rem} h1,h2,h3,p,label,.stMarkdown,.stCaption{color:var(--mx-text)}
    .hero{position:relative;overflow:hidden;display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:16px;padding:18px 22px;margin-bottom:18px;background:linear-gradient(112deg,#061526 0%,#0b3156 60%,#0a4d60 100%);border-radius:24px;box-shadow:0 14px 34px rgba(7,20,38,.18)}
    .hero:before{content:"";position:absolute;inset:0;background:radial-gradient(circle at 88% 24%,rgba(230,0,126,.42),transparent 25%),radial-gradient(circle at 72% 92%,rgba(0,169,79,.35),transparent 28%)}
    .hero>*{position:relative;z-index:1}.hero .league-logo{width:76px;height:58px;object-fit:contain;background:#fff;border-radius:15px;padding:8px}.hero .ball{width:116px;height:116px;border-radius:50%;object-fit:cover;border:4px solid rgba(255,255,255,.82)}
    .hero h1{margin:0;color:#fff;font-size:clamp(1.45rem,4vw,2.35rem)}.hero p{margin:3px 0 0;color:#d8e8f7}.hero .tag{display:inline-flex;margin-top:8px;padding:5px 11px;border-radius:999px;background:linear-gradient(90deg,var(--mx-green),#0bc46a);color:#fff;font-size:.78rem;font-weight:850}
    .login-shell{max-width:560px;margin:0 auto}.profile-card{display:flex;align-items:center;gap:14px;background:#fff;border:1px solid var(--mx-border);border-left:6px solid var(--mx-green);border-radius:18px;padding:15px 17px;margin:10px 0 16px;box-shadow:0 8px 20px rgba(15,23,42,.06)}
    .profile-card img{width:96px;height:96px;object-fit:contain}.profile-card .name{font-size:1.15rem;font-weight:900}.profile-card .sub{color:var(--mx-muted)}
    .section-note{background:linear-gradient(90deg,#e9fbf2,#f4fffa);border:1px solid #aee9ca;border-radius:14px;padding:11px 13px;color:#075f43;font-weight:750}
    .match-title{text-align:center;font-size:.78rem;color:var(--mx-muted);font-weight:800;margin-bottom:6px;text-transform:uppercase}.team-name{text-align:center;font-weight:900;font-size:.92rem;line-height:1.1;margin-top:5px;color:var(--mx-text)}.score-sep{text-align:center;font-size:1.65rem;font-weight:900;color:var(--mx-pink)}
    .privacy-lock{background:#fff5fb;border:1px solid #efb9d7;border-radius:14px;padding:12px;color:#8b1455}.privacy-open{background:#edfdf4;border:1px solid #b6e9ca;border-radius:14px;padding:12px;color:#0b6b3e;font-weight:750}
    .table-title{display:flex;align-items:center;justify-content:space-between;margin:.3rem 0 .8rem}.table-title h3{margin:0}.table-pill{background:var(--mx-navy);color:#fff;padding:5px 10px;border-radius:999px;font-size:.75rem;font-weight:800}
    .rank-table{width:100%;border-collapse:separate;border-spacing:0 7px}.rank-table th{padding:7px 10px;color:#667085;font-size:.74rem;text-transform:uppercase;text-align:left}.rank-table td{padding:10px;background:#fff;border-top:1px solid #e2e8f0;border-bottom:1px solid #e2e8f0}.rank-table td:first-child{border-left:4px solid var(--mx-green);border-radius:12px 0 0 12px;text-align:center;font-weight:950;width:52px}.rank-table td:last-child{border-right:1px solid #e2e8f0;border-radius:0 12px 12px 0}.rank-table tr.top1 td{background:linear-gradient(90deg,#2f741e,#3f8b29);color:#fff;border-color:#28651a}.rank-table tr.top1 small{color:#e8f7df!important}.rank-table tr.top2 td{background:linear-gradient(90deg,#1763a4,#2776b9);color:#fff;border-color:#15568e}.rank-table tr.top2 small{color:#e2f2ff!important}.rank-table tr.top3 td{background:linear-gradient(90deg,#4a86df,#5a97ec);color:#fff;border-color:#3c76c8}.rank-table tr.top3 small{color:#edf5ff!important}.rank-table tr.alt td{background:#f0f3f6}.rank-table tr.base td{background:#fff}.rank-table tr.qualifier td:first-child{border-left:7px solid #11a8ff}.rank-table tr.top1 .pts,.rank-table tr.top2 .pts,.rank-table tr.top3 .pts{color:#fff}.club-cell{display:flex;align-items:center;gap:10px;font-weight:850}.club-cell img{width:52px;height:52px;object-fit:contain}.pts{font-size:1.05rem;font-weight:950;color:var(--mx-navy)}
    [data-testid="stVerticalBlockBorderWrapper"]{background:var(--mx-card);border-color:var(--mx-border)!important;border-radius:18px!important;box-shadow:0 5px 16px rgba(7,26,51,.06)} div[data-testid="stMetric"]{background:#fff;border:1px solid var(--mx-border);padding:12px;border-radius:15px}
    .stButton>button,.stDownloadButton>button{border-radius:12px;font-weight:850;min-height:44px}.stButton>button[kind="primary"]{background:linear-gradient(90deg,var(--mx-green),#08bf69);border:0;color:#fff}
    div[data-baseweb="select"]>div,input{background:#fff!important;color:var(--mx-text)!important;border-color:#b8c7d9!important}[data-testid="stNumberInput"] input{text-align:center;font-size:1.4rem;font-weight:950;color:var(--mx-navy)!important;min-height:52px}.score-stack+[data-testid="stNumberInput"],.score-stack~[data-testid="stNumberInput"]{max-width:480px;margin-left:auto;margin-right:auto}
    [data-baseweb="tab-list"]{gap:5px;background:#e7edf5;padding:5px;border-radius:14px;overflow-x:auto}[data-baseweb="tab"]{border-radius:10px;color:var(--mx-text);white-space:nowrap}[aria-selected="true"]{background:#fff!important;color:var(--mx-navy)!important}
    [data-testid="stDataFrame"]{background:#fff;border-radius:14px;overflow:hidden}.stAlert{border-radius:14px}
    .versus-badge{display:flex;align-items:center;justify-content:center;margin:auto;width:42px;height:42px;border-radius:50%;background:var(--mx-navy);color:#fff;font-weight:950;font-size:.82rem;letter-spacing:.04em}
    .score-label{text-align:center;color:#64748b;font-size:.68rem;font-weight:900;letter-spacing:.12em;margin:2px 0 4px}
    .score-sep-lower{padding-top:24px;font-size:1.8rem;color:var(--mx-pink)}
    .pro-table-wrap{width:100%;overflow-x:auto;padding-bottom:4px}.pro-table{width:100%;border-collapse:separate;border-spacing:0 6px;min-width:640px}.pro-table th{background:var(--mx-navy);color:#fff;padding:9px 10px;text-transform:uppercase;font-size:.72rem;letter-spacing:.04em;text-align:center}.pro-table th:first-child{border-radius:10px 0 0 10px}.pro-table th:last-child{border-radius:0 10px 10px 0}.pro-table td{padding:9px 10px;text-align:center;border-top:1px solid #dce4ed;border-bottom:1px solid #dce4ed;background:#fff}.pro-table tbody tr:nth-child(even) td{background:#f0f3f6}.pro-table td:first-child{border-left:4px solid var(--mx-green);border-radius:10px 0 0 10px}.pro-table td:last-child{border-right:1px solid #dce4ed;border-radius:0 10px 10px 0}.pro-table .podium-1 td{background:#2f741e!important;color:#fff}.pro-table .podium-2 td{background:#1763a4!important;color:#fff}.pro-table .podium-3 td{background:#4a86df!important;color:#fff}.pro-table .qualifier td:first-child{border-left:7px solid #11a8ff}.player-cell{display:flex;align-items:center;justify-content:flex-start;gap:10px;min-width:220px;text-align:left}.mini-logo{display:block;width:52px;height:52px;min-width:52px;object-fit:contain;object-position:center;margin:0}.player-cell b{display:block;text-align:left;white-space:nowrap}.table-legend{display:flex;gap:12px;flex-wrap:wrap;margin:4px 0 10px;color:#475467;font-size:.78rem}.legend-bar{display:inline-block;width:6px;height:15px;background:#11a8ff;border-radius:4px;vertical-align:middle;margin-right:5px}.logo-stage img{width:126px!important;height:126px!important;object-fit:contain;margin:auto}.match-card-note{text-align:center;color:#667085;font-size:.72rem;margin-top:5px}
    .pro-table td:nth-child(2){text-align:left}.pro-table th:nth-child(2){text-align:left}
    .match-teams-row{display:grid;grid-template-columns:minmax(0,1fr) 48px minmax(0,1fr);align-items:center;gap:8px;width:100%;margin:2px 0 8px}.match-team{display:flex;flex-direction:column;align-items:center;justify-content:flex-start;min-width:0}.match-team img{width:132px;height:132px;max-width:100%;object-fit:contain;object-position:center}.match-team-name{text-align:center;font-weight:900;font-size:.9rem;line-height:1.15;margin-top:5px;color:var(--mx-text);min-height:2.1em;display:flex;align-items:center;justify-content:center}.match-vs{display:flex;align-items:center;justify-content:center;width:42px;height:42px;margin:auto;border-radius:50%;background:var(--mx-navy);color:#fff;font-weight:950;font-size:.82rem}.match-score-row{display:grid;grid-template-columns:minmax(0,1fr) 48px minmax(0,1fr);align-items:end;gap:8px}.match-score-dash{text-align:center;padding-bottom:14px;font-size:1.8rem;font-weight:900;color:var(--mx-pink)}
    [class*="st-key-match_card_"] [data-testid="stHorizontalBlock"]{display:flex!important;flex-direction:row!important;flex-wrap:nowrap!important;align-items:flex-end!important;gap:.45rem!important}
    [class*="st-key-match_card_"] [data-testid="column"]{min-width:0!important;flex:1 1 0!important;width:auto!important}
    [class*="st-key-match_card_"] [data-testid="column"]:nth-child(2){flex:0 0 48px!important}
    .survivor-required{margin-top:16px;padding:14px;border:1px solid #b8e7ce;border-radius:16px;background:linear-gradient(90deg,#effcf5,#f8fffb)}
    .survivor-required h4{margin:0 0 3px;color:#075f43}.survivor-required p{margin:0;color:#476357;font-size:.82rem}
    @media(max-width:640px){.player-cell{min-width:190px;gap:8px}.mini-logo{width:48px;height:48px;min-width:48px}.pro-table td{padding:8px 7px}.block-container{padding-left:.55rem;padding-right:.55rem}.hero{grid-template-columns:auto 1fr;padding:13px}.hero .league-logo{width:58px;height:46px}.hero .ball{display:none}.hero h1{font-size:1.35rem}.team-name{font-size:.75rem}.profile-card img{width:76px;height:76px}[data-testid="stNumberInput"] input{font-size:1.15rem}.stTabs [data-baseweb="tab"]{font-size:.73rem;padding-left:7px;padding-right:7px}}
    </style>
    """, unsafe_allow_html=True)


def _data_uri(path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def brand():
    league = _data_uri(ASSETS / "liga_mx_logo.png")
    ball = _data_uri(ASSETS / "liga_mx_balon.png")
    st.markdown(
        f'<div class="hero"><img class="league-logo" src="{league}" alt="Liga MX">'
        f'<div><h1>{APP_NAME}</h1><p>Apertura 2026 · La quiniela oficial del grupo</p><span class="tag">Quiniela · Survivor · Duelos</span></div>'
        f'<img class="ball" src="{ball}" alt="Balón Liga MX"></div>', unsafe_allow_html=True)


def result_type(home, away):
    if home is None or away is None:
        return None
    return "L" if home > away else "V" if home < away else "E"


def score_prediction(ph, pa, rh, ra):
    if rh is None or ra is None:
        return 0
    if (ph, pa) == (rh, ra):
        return 2
    return 1 if result_type(ph, pa) == result_type(rh, ra) else 0


def show_team(column, team, width=104):
    with column:
        st.image(str(team_logo(team)), width=width)
        st.markdown(f'<div class="team-name">{TEAM_SHORT.get(team, team)}</div>', unsafe_allow_html=True)


def match_score_card(match, previous=None, locked=False, prefix="p"):
    """Tarjeta horizontal: ambos escudos permanecen alineados en móvil y escritorio."""
    card_key = f"match_card_{prefix}_{match['id']}".replace(" ", "_").replace(".", "_")
    with st.container(border=True, key=card_key):
        kickoff = datetime.fromisoformat(match["kickoff"]).strftime("%d %b · %H:%M")
        home_logo = _data_uri(team_logo(match["home_team"]))
        away_logo = _data_uri(team_logo(match["away_team"]))
        home_name = TEAM_SHORT.get(match["home_team"], match["home_team"])
        away_name = TEAM_SHORT.get(match["away_team"], match["away_team"])
        st.markdown(
            f'<div class="match-title">{kickoff}</div>'
            f'<div class="match-teams-row">'
            f'<div class="match-team"><img src="{home_logo}" alt="{home_name}"><div class="match-team-name">{home_name}</div></div>'
            f'<div class="match-vs">VS</div>'
            f'<div class="match-team"><img src="{away_logo}" alt="{away_name}"><div class="match-team-name">{away_name}</div></div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        # En móvil los controles se apilan para evitar desplazamiento horizontal;
        # los escudos se mantienen alineados en la misma fila.
        st.markdown('<div class="score-stack">', unsafe_allow_html=True)
        st.markdown(f'<div class="score-team-label"><span>LOCAL</span><b>{home_name}</b></div>', unsafe_allow_html=True)
        home = st.number_input(
            f"Goles {match['home_team']}", min_value=0, max_value=20,
            value=int(previous["home_score"]) if previous else 0,
            key=f"{prefix}h{match['id']}", disabled=locked, label_visibility="collapsed",
        )
        st.markdown(f'<div class="score-team-label visitor"><span>VISITANTE</span><b>{away_name}</b></div>', unsafe_allow_html=True)
        away = st.number_input(
            f"Goles {match['away_team']}", min_value=0, max_value=20,
            value=int(previous["away_score"]) if previous else 0,
            key=f"{prefix}a{match['id']}", disabled=locked, label_visibility="collapsed",
        )
        st.markdown('</div>', unsafe_allow_html=True)
        return home, away


def standings():
    with conn() as c:
        users = c.execute("SELECT id,name,team FROM users WHERE is_admin=0").fetchall()
        rows = c.execute("""
            SELECT p.user_id,r.number jornada,p.home_score ph,p.away_score pa,
                   m.home_score rh,m.away_score ra
            FROM predictions p JOIN matches m ON m.id=p.match_id
            JOIN rounds r ON r.id=m.round_id
        """).fetchall()
    data = {u["id"]: {"USER_ID":u["id"], "JUGADOR":u["name"], "EQUIPO":TEAM_SHORT.get(u["team"],u["team"]), "TOTAL":0, "EXACTOS":0, "ACIERTOS":0} for u in users}
    for row in rows:
        points = score_prediction(row["ph"], row["pa"], row["rh"], row["ra"])
        column = f"J{row['jornada']}"
        data[row["user_id"]][column] = data[row["user_id"]].get(column, 0) + points
        data[row["user_id"]]["TOTAL"] += points
        if row["rh"] is not None and row["ra"] is not None:
            if (row["ph"], row["pa"]) == (row["rh"], row["ra"]): data[row["user_id"]]["EXACTOS"] += 1
            if result_type(row["ph"], row["pa"]) == result_type(row["rh"], row["ra"]): data[row["user_id"]]["ACIERTOS"] += 1
    df = pd.DataFrame(data.values()).fillna(0)
    # El Excel usa para Duelos: puntos, diferencia de goles y goles a favor.
    # Esos mismos valores sirven como desempate secundario en la tabla general.
    duel = duel_standings(add_position=False).set_index("JUGADOR") if len(data) else pd.DataFrame()
    df["DUELO_PTS"] = df["JUGADOR"].map(duel["PTS"] if not duel.empty else {}).fillna(0)
    df["DUELO_DIF"] = df["JUGADOR"].map(duel["DIF"] if not duel.empty else {}).fillna(0)
    df["DUELO_GF"] = df["JUGADOR"].map(duel["GF"] if not duel.empty else {}).fillna(0)
    journeys = sorted([x for x in df.columns if x.startswith("J") and x[1:].isdigit()], key=lambda x: int(x[1:]))
    df = df[["USER_ID","JUGADOR","EQUIPO","TOTAL","EXACTOS","ACIERTOS","DUELO_PTS","DUELO_DIF","DUELO_GF"] + journeys]
    df = df.sort_values(["TOTAL","DUELO_PTS","DUELO_DIF","DUELO_GF","EXACTOS","ACIERTOS","JUGADOR"], ascending=[False,False,False,False,False,False,True]).reset_index(drop=True)
    df.insert(0, "POS", range(1, len(df)+1))
    return df



def render_rank_table(df, title="Tabla general"):
    rows=[]
    for _,r in df.iterrows():
        team_full=next((team for _,name,team in PLAYERS if name==r["JUGADOR"]), r.get("EQUIPO",""))
        logo=_data_uri(team_logo(team_full)) if team_full in TEAM_SLUG else ""
        pos=int(r["POS"]); cls="top1" if pos==1 else "top2" if pos==2 else "top3" if pos==3 else ("alt" if pos%2==0 else "base")
        if pos <= 8: cls += " qualifier"
        points=int(r["TOTAL"] if "TOTAL" in r else r.get("PTS",0))
        extra = f'<span class="tie-info">Exactos: {int(r.get("EXACTOS",0))}</span>' if "EXACTOS" in r else ""
        rows.append(f'<tr class="{cls}"><td>{pos}</td><td><div class="club-cell"><img src="{logo}" alt="{team_full}"><span>{r["JUGADOR"]}<br><small style="color:#667085;font-weight:600">{TEAM_SHORT.get(team_full,team_full)} {extra}</small></span></div></td><td class="pts">{points}</td></tr>')
    legend='<div class="table-legend"><span><i class="legend-bar"></i>Top 8: clasifica a elección de campeón</span><span>Desempate: puntos de duelos, diferencia, GF y exactos</span></div>' if title.lower().startswith("tabla general") else ''
    html=f'<div class="table-title"><h3>{title}</h3><span class="table-pill">Actualizada en tiempo real</span></div>{legend}<table class="rank-table"><thead><tr><th>Pos.</th><th>Participante</th><th>Puntos</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
    st.markdown(html,unsafe_allow_html=True)


def render_pro_table(df, title, rank_col="POS", team_by_player=True, qualifier_top8=False):
    if df is None or df.empty:
        st.info("Todavía no hay información disponible."); return
    visible=df.copy()
    cols=list(visible.columns)
    headers=''.join(f'<th>{c}</th>' for c in cols)
    body=[]
    for idx,row in visible.iterrows():
        pos=int(row[rank_col]) if rank_col in row and str(row[rank_col]).replace('.0','').isdigit() else None
        cls = f'podium-{pos}' if pos in (1,2,3) else ''
        if qualifier_top8 and pos and pos<=8: cls += ' qualifier'
        cells=[]
        for col in cols:
            val=row[col]
            if col in ("JUGADOR","PARTICIPANTE") and team_by_player:
                team=next((t for _,n,t in PLAYERS if n==str(val)),None)
                if team:
                    logo=_data_uri(team_logo(team)); val=f'<div class="player-cell"><img class="mini-logo" src="{logo}" alt="{team}"><b>{val}</b></div>'
            if isinstance(val,float): val=f'{val:g}'
            cells.append(f'<td>{val}</td>')
        body.append(f'<tr class="{cls}">{"".join(cells)}</tr>')
    st.markdown(f'<div class="table-title"><h3>{title}</h3></div><div class="pro-table-wrap"><table class="pro-table"><thead><tr>{headers}</tr></thead><tbody>{"".join(body)}</tbody></table></div>',unsafe_allow_html=True)

def round_submission_status(round_id):
    with conn() as c:
        total_matches = c.execute("SELECT COUNT(*) FROM matches WHERE round_id=?", (round_id,)).fetchone()[0]
        users = c.execute("SELECT id,name FROM users WHERE is_admin=0 ORDER BY name").fetchall()
        counts = {row["user_id"]: row["n"] for row in c.execute("""
            SELECT p.user_id, COUNT(*) n FROM predictions p
            JOIN matches m ON m.id=p.match_id WHERE m.round_id=? GROUP BY p.user_id
        """, (round_id,)).fetchall()}
        survivor_users = {row["user_id"] for row in c.execute(
            "SELECT user_id FROM survivor_picks WHERE round_id=?", (round_id,)
        ).fetchall()}
        round_row = c.execute("SELECT reveal_override FROM rounds WHERE id=?", (round_id,)).fetchone()
        override = bool(round_row and round_row["reveal_override"])
    rows = []
    for user in users:
        captured = counts.get(user["id"], 0)
        survivor_ok = user["id"] in survivor_users
        ready = captured == total_matches and survivor_ok
        rows.append({
            "JUGADOR": user["name"],
            "CAPTURADOS": captured,
            "TOTAL": total_matches,
            "SURVIVOR": "Listo" if survivor_ok else "Pendiente",
            "ESTADO": "Listo" if ready else "Pendiente",
        })
    complete = bool(total_matches and all(row["ESTADO"] == "Listo" for row in rows))
    return rows, complete, override


def public_predictions(round_id):
    status, complete, override = round_submission_status(round_id)
    can_view = complete or override
    if not can_view:
        ready = sum(1 for row in status if row["ESTADO"] == "Listo")
        st.markdown(
            f'<div class="privacy-lock">🔒 Los pronósticos se mostrarán cuando los 18 participantes terminen, '
            f'o cuando el administrador autorice su publicación. Avance actual: <b>{ready}/18</b>.</div>',
            unsafe_allow_html=True,
        )
        return
    with conn() as c:
        matches = c.execute("SELECT * FROM matches WHERE round_id=? ORDER BY kickoff", (round_id,)).fetchall()
        users = c.execute("SELECT id,name FROM users WHERE is_admin=0 ORDER BY name").fetchall()
        predictions = c.execute("""
            SELECT p.user_id,p.match_id,p.home_score,p.away_score FROM predictions p
            JOIN matches m ON m.id=p.match_id WHERE m.round_id=?
        """, (round_id,)).fetchall()
    lookup = {(p["user_id"], p["match_id"]):(p["home_score"],p["away_score"]) for p in predictions}
    rows = []
    for user in users:
        row = {"PARTICIPANTE":user["name"]}
        for i, match in enumerate(matches, 1):
            score = lookup.get((user["id"], match["id"]))
            row[f"P{i}"] = f"{score[0]}-{score[1]}" if score else "—"
        rows.append(row)
    if complete:
        message = "✅ Todos terminaron. Los pronósticos ya son visibles para el grupo."
    else:
        message = "🔓 Publicación autorizada por el administrador. Los jugadores pendientes aparecen con guiones."
    st.markdown(f'<div class="privacy-open">{message}</div>', unsafe_allow_html=True)
    render_pro_table(pd.DataFrame(rows), "Pronósticos del grupo", rank_col="", team_by_player=True)
    with st.expander("Ver qué partido corresponde a P1, P2, P3…"):
        render_pro_table(pd.DataFrame([{ "PARTIDO":f"P{i}", "ENCUENTRO":f"{TEAM_SHORT.get(m['home_team'],m['home_team'])} vs {TEAM_SHORT.get(m['away_team'],m['away_team'])}"} for i,m in enumerate(matches,1)]), "Clave de partidos", rank_col="", team_by_player=False)


def login():
    brand()
    st.markdown('<div class="login-shell">', unsafe_allow_html=True)
    st.subheader("Iniciar sesión")
    options = [(code,name,team) for code,name,team in PLAYERS] + [("ADMIN","Administrador","")]
    labels = [name for _,name,_ in options]
    selected_name = st.selectbox("Tu nombre", labels)
    code, name, team = next(item for item in options if item[1] == selected_name)
    if code != "ADMIN":
        logo = team_logo(team)
        logo_data = base64.b64encode(logo.read_bytes()).decode("ascii")
        st.markdown(
            f'<div class="profile-card"><img src="data:image/png;base64,{logo_data}" alt="{team}">'
            f'<div><div class="name">{name}</div><div class="sub">Equipo de duelos: {TEAM_SHORT.get(team,team)}</div></div></div>',
            unsafe_allow_html=True,
        )
    pin = st.text_input("PIN personal", type="password", placeholder="Escribe tu PIN")
    if st.button("Entrar", type="primary", use_container_width=True):
        with conn() as c:
            user = c.execute("SELECT * FROM users WHERE code=? AND pin_hash=?", (code, hash_pin(pin))).fetchone()
        if user:
            st.session_state.user = dict(user)
            st.rerun()
        else:
            st.error("El nombre o el PIN no son correctos.")
    st.caption("Cada participante tiene un PIN diferente. No lo compartas.")
    st.markdown('</div>', unsafe_allow_html=True)


def round_points(user_id, journey):
    with conn() as c:
        rows = c.execute("""
            SELECT p.home_score ph,p.away_score pa,m.home_score rh,m.away_score ra
            FROM predictions p JOIN matches m ON m.id=p.match_id JOIN rounds r ON r.id=m.round_id
            WHERE p.user_id=? AND r.number=?
        """, (user_id, journey)).fetchall()
    return sum(score_prediction(x["ph"],x["pa"],x["rh"],x["ra"]) for x in rows)


def round_complete(journey):
    with conn() as c:
        row = c.execute("""
            SELECT COUNT(*) n,SUM(CASE WHEN m.home_score IS NOT NULL AND m.away_score IS NOT NULL THEN 1 ELSE 0 END) d
            FROM matches m JOIN rounds r ON r.id=m.round_id WHERE r.number=?
        """, (journey,)).fetchone()
    return bool(row["n"] and row["n"] == row["d"])


def duels_round(journey):
    with conn() as c:
        users = {u["team"]:u for u in c.execute("SELECT id,name,team FROM users WHERE is_admin=0")}
        games = c.execute("""SELECT m.home_team,m.away_team FROM matches m JOIN rounds r ON r.id=m.round_id
                             WHERE r.number=? ORDER BY m.id""", (journey,)).fetchall()
    output = []
    complete = round_complete(journey)
    for game in games:
        home, away = users.get(game["home_team"]), users.get(game["away_team"])
        if not home or not away:
            continue
        hp, ap = round_points(home["id"],journey), round_points(away["id"],journey)
        if not complete: hd=ad=0; result="Pendiente"
        elif hp>ap: hd,ad,result=3,0,home["name"]
        elif hp<ap: hd,ad,result=0,3,away["name"]
        else: hd,ad,result=1,1,"Empate"
        output.append({"J":journey,"LOCAL":home["name"],"VISITANTE":away["name"],"QUINIELA":f"{hp}-{ap}","DUELO":f"{hd}-{ad}","RESULTADO":result})
    return output


def duel_standings(add_position=True):
    data = {name:{"JUGADOR":name,"EQUIPO":TEAM_SHORT.get(team,team),"PTS":0,"JG":0,"JE":0,"JP":0,"GF":0,"GC":0,"DIF":0} for _,name,team in PLAYERS}
    for journey in range(1,18):
        if not round_complete(journey): continue
        for row in duels_round(journey):
            a,b=row["LOCAL"],row["VISITANTE"]
            qa,qb=map(int,row["QUINIELA"].split("-")); pa,pb=map(int,row["DUELO"].split("-"))
            data[a]["PTS"]+=pa; data[b]["PTS"]+=pb
            data[a]["GF"]+=qa; data[a]["GC"]+=qb; data[b]["GF"]+=qb; data[b]["GC"]+=qa
            if pa==3: data[a]["JG"]+=1; data[b]["JP"]+=1
            elif pb==3: data[b]["JG"]+=1; data[a]["JP"]+=1
            else: data[a]["JE"]+=1; data[b]["JE"]+=1
    for row in data.values(): row["DIF"]=row["GF"]-row["GC"]
    df=pd.DataFrame(data.values()).sort_values(["PTS","DIF","GF","JG","JUGADOR"],ascending=[False,False,False,False,True]).reset_index(drop=True)
    if add_position: df.insert(0,"POS",range(1,len(df)+1))
    return df


def survivor_status():
    with conn() as c:
        users=c.execute("SELECT id,name,team FROM users WHERE is_admin=0").fetchall()
        picks=c.execute("""SELECT sp.user_id,sp.team,m.home_team,m.away_team,m.home_score,m.away_score
                           FROM survivor_picks sp JOIN rounds r ON r.id=sp.round_id
                           LEFT JOIN matches m ON m.round_id=r.id AND (m.home_team=sp.team OR m.away_team=sp.team)""").fetchall()
    data={u["id"]:{"JUGADOR":u["name"],"EQUIPO":TEAM_SHORT.get(u["team"],u["team"]),"VIDAS":3.0,"ELECCIONES":0} for u in users}
    for row in picks:
        data[row["user_id"]]["ELECCIONES"]+=1
        if row["home_score"] is None: continue
        gf=row["home_score"] if row["team"]==row["home_team"] else row["away_score"]
        ga=row["away_score"] if row["team"]==row["home_team"] else row["home_score"]
        data[row["user_id"]]["VIDAS"]-=1 if gf<ga else (.5 if gf==ga else 0)
    df=pd.DataFrame(data.values()).sort_values(["VIDAS","ELECCIONES","JUGADOR"],ascending=[False,False,True]).reset_index(drop=True)
    df.insert(0,"POS",range(1,len(df)+1)); return df


def survivor_form_selection(user, round_row, locked, key_prefix="combined"):
    """Selector Survivor para enviarse junto con los pronósticos."""
    with conn() as c:
        used=[x["team"] for x in c.execute("SELECT team FROM survivor_picks WHERE user_id=?",(user["id"],))]
        old=c.execute("SELECT team FROM survivor_picks WHERE user_id=? AND round_id=?",(user["id"],round_row["id"])).fetchone()
        matches=c.execute("SELECT home_team,away_team FROM matches WHERE round_id=?",(round_row["id"],)).fetchall()
    teams=sorted({t for match in matches for t in (match["home_team"],match["away_team"])})
    available=[t for t in teams if t not in used or (old and t==old["team"])]
    st.markdown('<div class="survivor-required"><h4>Selección Survivor obligatoria</h4><p>Debes elegir un equipo para poder enviar toda la jornada. No podrás repetirlo en jornadas posteriores.</p></div>', unsafe_allow_html=True)
    if not available:
        st.error("No tienes equipos disponibles para Survivor en esta jornada.")
        return None
    options=[None]+available
    default_index=options.index(old["team"]) if old and old["team"] in options else 0
    pick=st.selectbox(
        "Equipo Survivor", options, index=default_index,
        format_func=lambda x: "Selecciona un equipo" if x is None else TEAM_SHORT.get(x,x),
        disabled=locked, key=f"{key_prefix}_survivor_{round_row['id']}"
    )
    if pick:
        cols=st.columns([1,1,1])
        cols[1].image(str(team_logo(pick)),width=120)
        cols[1].markdown(f'<div class="team-name">{TEAM_SHORT.get(pick,pick)}</div>',unsafe_allow_html=True)
    return pick


def survivor_pick(user, round_row, locked):
    with conn() as c:
        used=[x["team"] for x in c.execute("SELECT team FROM survivor_picks WHERE user_id=?",(user["id"],))]
        old=c.execute("SELECT team FROM survivor_picks WHERE user_id=? AND round_id=?",(user["id"],round_row["id"])).fetchone()
        matches=c.execute("SELECT home_team,away_team FROM matches WHERE round_id=?",(round_row["id"],)).fetchall()
    teams=sorted({t for match in matches for t in (match["home_team"],match["away_team"])})
    available=[t for t in teams if t not in used or (old and t==old["team"])]
    st.caption("Gana: conserva vidas · Empata: pierde 0.5 · Pierde: pierde 1 · No se repiten equipos.")
    if not available:
        st.warning("No tienes equipos disponibles."); return
    pick=st.selectbox("Elige tu equipo Survivor",available,format_func=lambda x:TEAM_SHORT.get(x,x),disabled=locked)
    center=st.columns([1,1,1])[1]
    center.image(str(team_logo(pick)),width=132)
    center.markdown(f'<div class="team-name">{TEAM_SHORT.get(pick,pick)}</div>',unsafe_allow_html=True)
    if st.button("Guardar Survivor",type="primary",disabled=locked,use_container_width=True):
        try:
            with conn() as c:
                c.execute("""INSERT INTO survivor_picks(user_id,round_id,team,submitted_at) VALUES(?,?,?,?)
                             ON CONFLICT(user_id,round_id) DO UPDATE SET team=excluded.team,submitted_at=excluded.submitted_at""",
                          (user["id"],round_row["id"],pick,now_local().isoformat()))
            st.success("Elección guardada.")
        except psycopg2.IntegrityError:
            st.error("Ese equipo ya fue utilizado.")


def champion_order():
    return standings().head(8)[["POS","USER_ID","JUGADOR","TOTAL"]]


def champion_view(user=None, admin=False):
    with conn() as c:
        active_row = c.execute("SELECT value FROM settings WHERE key='champion_draft_active'").fetchone()
        active = bool(active_row and active_row[0] == "1")
        eligible=[x["team"] for x in c.execute("SELECT team FROM champion_eligible")]
        picks=c.execute("""SELECT cp.pick_order,u.id user_id,u.name,cp.team FROM champion_picks cp
                           JOIN users u ON u.id=cp.user_id ORDER BY cp.pick_order""").fetchall()
    if picks:
        render_pro_table(pd.DataFrame([{"TURNO":x["pick_order"],"JUGADOR":x["name"],"CAMPEÓN":TEAM_SHORT.get(x["team"],x["team"])} for x in picks]), "Selecciones de campeón", rank_col="", team_by_player=True)
    if not active: st.info("La selección de campeón todavía no está activa."); return
    if len(picks)>=8: st.success("La selección terminó."); return
    order=champion_order(); picked_ids={x["user_id"] for x in picks}; picked_teams={x["team"] for x in picks}
    nxt=order[~order.USER_ID.isin(picked_ids)].iloc[0]
    st.write(f"Turno actual: **#{int(nxt.POS)} {nxt.JUGADOR}**")
    if admin: return
    if user["id"] not in set(order.USER_ID): st.warning("Solo participan los primeros 8."); return
    if user["id"] in picked_ids: st.success("Ya elegiste."); return
    if user["id"]!=int(nxt.USER_ID): st.warning("Todavía no es tu turno."); return
    available=[t for t in eligible if t not in picked_teams]
    if not available: st.error("El administrador debe cargar los equipos elegibles."); return
    team=st.selectbox("Equipo campeón",available,format_func=lambda x:TEAM_SHORT.get(x,x))
    if st.button("Confirmar campeón",type="primary",use_container_width=True):
        with conn() as c:
            c.execute("INSERT INTO champion_picks(user_id,team,pick_order,submitted_at) VALUES(?,?,?,?)",(user["id"],team,len(picks)+1,now_local().isoformat()))
        st.rerun()


def player_view(user):
    logo_data=base64.b64encode(team_logo(user["team"]).read_bytes()).decode("ascii")
    st.markdown(f'<div class="profile-card"><img src="data:image/png;base64,{logo_data}" alt="{user["team"]}"><div><div class="name">{user["name"]}</div><div class="sub">Equipo de duelos: {TEAM_SHORT.get(user["team"],user["team"])}</div></div></div>',unsafe_allow_html=True)
    table=standings(); me=table[table.JUGADOR==user["name"]].iloc[0]
    duel_df=duel_standings(); duel=duel_df[duel_df["JUGADOR"]==user["name"]].iloc[0]
    survivor_df=survivor_status(); survivor=survivor_df[survivor_df["JUGADOR"]==user["name"]].iloc[0]
    a,b,c,d=st.columns(4); a.metric("Posición",f"#{int(me.POS)}"); b.metric("Puntos",int(me.TOTAL)); c.metric("Duelos",int(duel.PTS)); d.metric("Vidas",f"{survivor.VIDAS:g}")
    tabs=st.tabs(["Pronósticos","Grupo","Survivor","Tabla","Duelos","Campeón"])
    with tabs[0]:
        with conn() as c: rounds=c.execute("SELECT * FROM rounds ORDER BY number").fetchall()
        choices={f"Jornada {r['number']}":r for r in rounds}; round_row=choices[st.selectbox("Jornada",list(choices))]
        locked=not round_row["is_open"] or now_local()>datetime.fromisoformat(round_row["deadline"])
        st.markdown(f'<div class="section-note">{"🟢 Jornada abierta" if not locked else "🔒 Jornada cerrada"}</div>',unsafe_allow_html=True)
        with conn() as c:
            matches=c.execute("SELECT * FROM matches WHERE round_id=? ORDER BY kickoff",(round_row["id"],)).fetchall()
            previous={x["match_id"]:x for x in c.execute("SELECT * FROM predictions WHERE user_id=?",(user["id"],))}
        values=[]
        for match in matches:
            h,a=match_score_card(match,previous.get(match["id"]),locked,prefix=f"j{round_row['number']}_")
            values.append((match["id"],h,a))
        survivor_choice=survivor_form_selection(user,round_row,locked,key_prefix=f"j{round_row['number']}")
        if st.button("Enviar pronósticos y Survivor",type="primary",disabled=locked,use_container_width=True):
            if not survivor_choice:
                st.error("Debes seleccionar tu equipo Survivor antes de enviar la jornada.")
            else:
                try:
                    with conn() as c:
                        for match_id,h,a in values:
                            c.execute("""INSERT INTO predictions(user_id,match_id,home_score,away_score,submitted_at) VALUES(?,?,?,?,?)
                                         ON CONFLICT(user_id,match_id) DO UPDATE SET home_score=excluded.home_score,away_score=excluded.away_score,submitted_at=excluded.submitted_at""",
                                      (user["id"],match_id,h,a,now_local().isoformat()))
                        c.execute("""INSERT INTO survivor_picks(user_id,round_id,team,submitted_at) VALUES(?,?,?,?)
                                     ON CONFLICT(user_id,round_id) DO UPDATE SET team=excluded.team,submitted_at=excluded.submitted_at""",
                                  (user["id"],round_row["id"],survivor_choice,now_local().isoformat()))
                    st.success("Jornada enviada: pronósticos y Survivor quedaron guardados.")
                except psycopg2.IntegrityError:
                    st.error("Ese equipo Survivor ya fue utilizado en otra jornada.")
    with tabs[1]:
        with conn() as c: rounds=c.execute("SELECT * FROM rounds ORDER BY number").fetchall()
        choices={f"Jornada {r['number']}":r for r in rounds}; round_row=choices[st.selectbox("Pronósticos del grupo",list(choices))]
        public_predictions(round_row["id"])
    with tabs[2]:
        st.info("La elección Survivor se realiza obligatoriamente al final de la pestaña Pronósticos y se envía junto con toda la jornada.")
        render_pro_table(survivor_status(), "Tabla Survivor")
    with tabs[3]: render_rank_table(table, "Tabla general de la quiniela")
    with tabs[4]:
        render_pro_table(duel_standings(), "Tabla general de duelos")
        journey=st.selectbox("Detalle de jornada",range(1,18)); render_pro_table(pd.DataFrame(duels_round(journey)), f"Duelos · Jornada {journey}", rank_col="", team_by_player=False)
    with tabs[5]: champion_view(user=user)


def admin_view():
    tabs=st.tabs(["Resultados","Captura manual","Jornadas","Entregas","Participantes","Tabla","Duelos","Survivor","Campeón"])
    with tabs[0]:
        with conn() as c: matches=c.execute("""SELECT m.*,r.number FROM matches m JOIN rounds r ON r.id=m.round_id ORDER BY r.number,m.kickoff""").fetchall()
        options={f"J{x['number']} · {TEAM_SHORT.get(x['home_team'],x['home_team'])} vs {TEAM_SHORT.get(x['away_team'],x['away_team'])}":x for x in matches}
        match=options[st.selectbox("Partido",list(options))]
        current={"home_score":int(match["home_score"] or 0),"away_score":int(match["away_score"] or 0)}
        home,away=match_score_card(match,current,False,prefix="admin_")
        if st.button("Guardar resultado oficial",type="primary",use_container_width=True):
            with conn() as c: c.execute("UPDATE matches SET home_score=?,away_score=? WHERE id=?",(home,away,match["id"]))
            st.success("Resultado guardado.")
    with tabs[1]:
        st.subheader("Captura manual de pronósticos")
        st.caption("Úsala para registrar marcadores recibidos por WhatsApp. Puedes capturar cualquier jornada aunque ya esté cerrada.")
        with conn() as c:
            rounds=c.execute("SELECT * FROM rounds ORDER BY number").fetchall()
            players=c.execute("SELECT * FROM users WHERE is_admin=0 ORDER BY CASE WHEN name='Joan Santos' THEN 0 ELSE 1 END, name").fetchall()
        round_options={f"Jornada {r['number']}":r for r in rounds}
        player_options={f"{u['name']} · {TEAM_SHORT.get(u['team'],u['team'])}":u for u in players}
        a,b=st.columns(2)
        round_row=round_options[a.selectbox("Jornada a capturar",list(round_options),key="manual_round")]
        selected_user=player_options[b.selectbox("Participante",list(player_options),key="manual_player")]
        st.markdown(f'<div class="section-note">Capturando para <b>{selected_user["name"]}</b> · Jornada {round_row["number"]}</div>',unsafe_allow_html=True)
        with conn() as c:
            matches=c.execute("SELECT * FROM matches WHERE round_id=? ORDER BY kickoff",(round_row["id"],)).fetchall()
            previous={x["match_id"]:x for x in c.execute("SELECT * FROM predictions WHERE user_id=?",(selected_user["id"],))}
        manual_values=[]
        for match in matches:
            h,a_score=match_score_card(match,previous.get(match["id"]),False,prefix=f"manual_{selected_user['id']}_{round_row['id']}_")
            manual_values.append((match["id"],h,a_score))
        survivor_choice=survivor_form_selection(selected_user,round_row,False,key_prefix=f"manual_{selected_user['id']}_{round_row['id']}")
        if st.button("Guardar captura manual",type="primary",use_container_width=True,key=f"save_manual_{selected_user['id']}_{round_row['id']}"):
            try:
                with conn() as c:
                    for match_id,h,a_score in manual_values:
                        c.execute("""INSERT INTO predictions(user_id,match_id,home_score,away_score,submitted_at) VALUES(?,?,?,?,?)
                                     ON CONFLICT(user_id,match_id) DO UPDATE SET home_score=excluded.home_score,away_score=excluded.away_score,submitted_at=excluded.submitted_at""",
                                  (selected_user["id"],match_id,h,a_score,now_local().isoformat()))
                    if survivor_choice:
                        c.execute("""INSERT INTO survivor_picks(user_id,round_id,team,submitted_at) VALUES(?,?,?,?)
                                     ON CONFLICT(user_id,round_id) DO UPDATE SET team=excluded.team,submitted_at=excluded.submitted_at""",
                                  (selected_user["id"],round_row["id"],survivor_choice,now_local().isoformat()))
                if survivor_choice:
                    st.success(f"Pronósticos y Survivor de {selected_user['name']} guardados correctamente.")
                else:
                    st.warning(f"Pronósticos de {selected_user['name']} guardados. La entrega seguirá pendiente hasta registrar Survivor.")
            except psycopg2.IntegrityError:
                st.error("Ese participante ya utilizó ese equipo Survivor en otra jornada. Elige otro.")
    with tabs[2]:
        with conn() as c: rounds=c.execute("SELECT * FROM rounds ORDER BY number").fetchall()
        for round_row in rounds:
            a,b=st.columns([4,1]); a.write(f"**Jornada {round_row['number']}** · {'ABIERTA' if round_row['is_open'] else 'CERRADA'} · límite {round_row['deadline']}")
            if b.button("Cerrar" if round_row["is_open"] else "Activar",key=f"r{round_row['id']}"):
                with conn() as c: c.execute("UPDATE rounds SET is_open=1-is_open WHERE id=?",(round_row["id"],))
                st.rerun()
    with tabs[3]:
        with conn() as c: rounds=c.execute("SELECT * FROM rounds ORDER BY number").fetchall()
        choices={f"Jornada {r['number']}":r for r in rounds}; round_row=choices[st.selectbox("Revisar entregas",list(choices))]
        status,complete,override=round_submission_status(round_row["id"])
        ready=sum(1 for row in status if row["ESTADO"]=="Listo")
        visible = complete or override
        a,b=st.columns(2); a.metric("Entregaron",f"{ready}/18"); b.metric("Publicación", "Visible" if visible else "Bloqueada")
        if not complete:
            button_label = "Revocar publicación anticipada" if override else "Autorizar publicación aunque falten jugadores"
            button_type = "secondary" if override else "primary"
            if st.button(button_label, type=button_type, use_container_width=True):
                with conn() as c:
                    c.execute("UPDATE rounds SET reveal_override=? WHERE id=?", (0 if override else 1, round_row["id"]))
                st.rerun()
            if override:
                st.warning("La publicación anticipada está activa. Los pronósticos ya son visibles aunque haya participantes pendientes.")
        elif override:
            # Cuando todos completan, la autorización ya no es necesaria; se limpia automáticamente.
            with conn() as c:
                c.execute("UPDATE rounds SET reveal_override=0 WHERE id=?", (round_row["id"],))
        render_pro_table(pd.DataFrame(status), "Control de entregas", rank_col="", team_by_player=True)
        public_predictions(round_row["id"])
    with tabs[4]:
        accesses=pd.DataFrame([(code,name,TEAM_SHORT.get(team,team),PLAYER_PINS[code]) for code,name,team in PLAYERS],columns=["CLAVE","PARTICIPANTE","EQUIPO","PIN"])
        st.warning("Comparte cada PIN de forma privada.")
        render_pro_table(accesses, "Accesos privados", rank_col="", team_by_player=True)
        st.download_button("Descargar accesos",accesses.to_csv(index=False).encode("utf-8-sig"),"accesos_privados.csv")
    with tabs[5]: render_rank_table(standings(), "Tabla general de la quiniela")
    with tabs[6]:
        render_pro_table(duel_standings(), "Tabla general de duelos")
        journey=st.selectbox("Jornada de duelos",range(1,18)); render_pro_table(pd.DataFrame(duels_round(journey)), f"Duelos · Jornada {journey}", rank_col="", team_by_player=False)
    with tabs[7]: render_pro_table(survivor_status(), "Tabla Survivor")
    with tabs[8]:
        render_pro_table(champion_order().drop(columns=["USER_ID"]), "Orden de elección", qualifier_top8=True)
        with conn() as c:
            current=[x["team"] for x in c.execute("SELECT team FROM champion_eligible")]
            active_row = c.execute("SELECT value FROM settings WHERE key='champion_draft_active'").fetchone()
        active = bool(active_row and active_row[0] == "1")
        eligible=st.multiselect("Equipos elegibles",ALL_TEAMS,default=current)
        if st.button("Guardar equipos elegibles"):
            with conn() as c:
                c.execute("DELETE FROM champion_eligible"); c.executemany("INSERT INTO champion_eligible VALUES(?)",[(x,) for x in eligible])
            st.success("Guardados.")
        if st.button("Desactivar selección" if active else "Activar selección",type="primary"):
            with conn() as c: c.execute("UPDATE settings SET value=? WHERE key='champion_draft_active'",("0" if active else "1",))
            st.rerun()
        champion_view(admin=True)
        if st.button("Reiniciar selección de campeón"):
            with conn() as c: c.execute("DELETE FROM champion_picks")
            st.rerun()


def main():
    st.set_page_config(page_title=APP_NAME,page_icon=str(ASSETS / "liga_mx_balon.png"),layout="wide",initial_sidebar_state="collapsed")
    inject_style(); init_db()
    if "user" not in st.session_state:
        login(); return
    brand(); user=st.session_state.user
    left,right=st.columns([5,1]); left.caption("Apertura 2026")
    if right.button("Salir",use_container_width=True):
        del st.session_state.user; st.rerun()
    admin_view() if user["is_admin"] else player_view(user)


if __name__ == "__main__":
    main()
