# -*- coding: utf-8 -*-
"""
sprint3_e2.py — Reconstrucción histórica E2 (Sprint 3A, William Tehuatle Sosa).
Diseño FAIL-CLOSED: ante insumos inválidos, errores de Git o invariantes no satisfechas
termina con código != 0 y NO publica resultados; la última salida válida queda intacta.

  A1  valida repositorio, tag/SHA y su correspondencia; rechaza insumos vacíos y rutas
      duplicadas; distingue error de lectura de Git de ruta ausente; escribe en staging y
      promueve de forma ATÓMICA (si la activación falla, restaura la salida previa).
  A2  identidad por LINAJES y EPISODIOS: alta verdadera, renombres >= 90 %, traslado vs baja,
      reintroducción y ruta reutilizada (episodio nuevo, sin heredar historia), copia candidata;
      project_id por configuración; clave única project_id+artifact_id+episode_id+decision_sha.
  A3  universo del árbol de cada corte (producción/pruebas); decision_time con zona; un evento
      se admite si es ancestro del corte y su instante de committer es <= al del corte (UTC);
      una fecha discordante aísla la observación.
  A4  E2_EVENTOS.csv (eventos incluidos y excluidos con motivo), evidence_status por campo y
      provenance_ref; antes de publicar reconstruye las 6 métricas sólo desde los eventos.
  A5  RUN_MANIFEST.json con SHA del código, insumos, configuración, cortes y huellas SHA-256
      (los datos de la ejecución van aparte); comparación de ejecuciones y verificación de huellas.

Comandos (desde la raíz del repositorio; en Windows use "py" en lugar de "python3"):
  run        <repo> <cortes.json> <seleccion.txt> <salida>   genera <salida>/run/
  verificar  <carpeta run/>                                   reconstruye métricas (sin Git)
  comparar   <run_1> <run_2> [--csv archivo.csv]              compara dos ejecuciones
  huellas    <carpeta run/ dentro de un clon>                 huellas en Git y en el clon
  casos      <salida> [--lang-repo <repo>]                    evidencia A2 (historias controladas)
  cortes     <repo> <cortes.json> <seleccion.txt> <run/> <salida>          evidencia A3
  metricas   <repo> <cortes.json> <seleccion.txt> <run/> <carpeta_sprint2> <salida>   evidencia A4
  universe   <repo> <tag|sha> [--sha SHA_ESPERADO]           universo .java del corte
  identity   <repo> <tag|sha> <ruta> [--sha SHA_ESPERADO]    identidad y métricas de una ruta
  --selftest [carpeta_fixture] [--registro evidencia_e2/pruebas.csv]

cortes.json: {"project_id": "commons-lang",
              "cortes": {"T3": {"tag": "rel/commons-lang-3.18.0", "sha": "5b59..."}, ...}}

Códigos de salida: 0 ok · 1 verificación/comparación con diferencias · 2 precondición o error
de Git · 3 invariante (no se publica) · 4 autoprueba con fallos.
"""
import subprocess, sys, os, json, hashlib, tempfile, shutil

# Git escribe nombres y rutas en UTF-8. Se lee SIEMPRE como UTF-8 (no con la codificación
# regional del sistema, que en Windows es cp1252): así los datos son iguales en cualquier equipo.
# La consola no debe abortar por un carácter que no pueda mostrar.
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(errors="replace")
    except Exception: pass

def die(msg, code=2):
    sys.stderr.write(f"ERROR[{code}]: {msg}\n"); sys.exit(code)

def git_raw(repo, *args):
    return subprocess.run(["git","-C",repo,*args], capture_output=True, encoding="utf-8", errors="replace")

def git(repo, *args):
    r = git_raw(repo, *args)
    if r.returncode != 0:
        die(f"git {' '.join(args)} -> rc={r.returncode}: {r.stderr.strip()[:200]}")
    return r.stdout

# ---------- A1: precondiciones y resolución de corte ----------
def ensure_repo(repo):
    if not os.path.isdir(repo): die(f"la ruta del repositorio no existe: {repo}")
    if git_raw(repo,"rev-parse","--git-dir").returncode != 0: die(f"no es un repositorio Git: {repo}")

def resolve_cut(repo, ref, expected_sha=None):
    """Resuelve un tag o SHA a su commit; si se da expected_sha, verifica correspondencia."""
    r = git_raw(repo,"rev-list","-n1", ref)
    if r.returncode != 0 or not r.stdout.strip():
        die(f"corte inválido (tag/SHA no existe): {ref}")
    sha = r.stdout.strip()
    if expected_sha and sha.lower() != expected_sha.lower():
        die(f"discrepancia tag/SHA: {ref} apunta a {sha[:12]}, se esperaba {expected_sha[:12]}", 2)
    return sha

def path_in_tree(repo, sha, path):
    """True si la ruta existe en el árbol del corte; False si está ausente.
       A1: un error de lectura de Git (rc != 0, p. ej. 128) NO es 'ausente' -> ABORTA,
       para no clasificar un fallo de lectura como 'no_nacido'."""
    r = git_raw(repo,"ls-tree","--name-only",sha,"--",path)
    if r.returncode != 0:
        die(f"error de lectura de Git para '{path}' en {sha[:12]} (rc={r.returncode}): {r.stderr.strip()[:160]}")
    return bool(r.stdout.strip())

# ---------- A3: universo elegible del árbol del corte ----------
def universe(repo, sha, ext=".java"):
    files = [l for l in git(repo,"ls-tree","-r","--name-only",sha).splitlines() if l.endswith(ext)]
    return sorted(files)

# ---------- A2: identidad por LINAJES y EPISODIOS ----------
# Regla (documentada en LONGITUDINAL_DATA_CONTRACT.md):
#  * Un LINAJE empieza en un ALTA VERDADERA (creación que no es renombre) y continúa por
#    RENOMBRES/MOVIMIENTOS detectados con similitud >= 90 % (git -M90%) en el commit completo.
#  * artifact_id = ruta raíz del linaje (donde ocurrió el alta verdadera).
#  * episode_id  = <ruta raíz>#ep<n>, n = número de ALTAS VERDADERAS en esa ruta hasta la raíz
#    (1, 2, 3, ...). Así una ruta reutilizada o un archivo reintroducido abre un episodio nuevo.
#  * La vida anterior en la misma ruta pudo terminar en BAJA (eliminación -> reintroducción,
#    continuidad lógica incierta) o en TRASLADO (renombre hacia otra ruta -> la ruta se reutiliza
#    para un archivo distinto). Ambos casos se distinguen y quedan registrados.
#  * Las métricas se calculan SEGMENTO POR SEGMENTO del linaje (ruta vigente entre dos
#    transiciones), nunca con --follow: una ruta reutilizada no mezcla historias.
_CACHE={}
def _memo(key, fn):
    if key not in _CACHE: _CACHE[key]=fn()
    return _CACHE[key]

def path_events_exact(repo, sha, path):
    """Altas/bajas del PATH EXACTO (sin --follow) hasta el corte, cronológicas.
       Sin --follow, un renombre-hacia-el-path se ve como una alta (A) de ese path."""
    def f():
        raw = git(repo,"log","--reverse","--name-status","--diff-filter=AD",
                  "--format=@@%H|%cs", sha, "--", path)
        ev=[]; cur=None
        for ln in raw.splitlines():
            if ln.startswith("@@"):
                h,d=ln[2:].split("|"); cur=(h,d)
            elif ln.strip() and cur:
                ev.append((cur[0],cur[1],ln.split("\t")[0]))   # 'A' o 'D'
        return ev
    return _memo(("ev",repo,sha,path),f)

def commit_renames(repo, c):
    """Renombres (R, similitud >= 90 %) del commit COMPLETO: [(origen, destino), ...].
       Se mira todo el commit (sin pathspec) porque un renombre sólo se ve con ambos lados."""
    def f():
        out=git(repo,"show","--name-status","-M90%","--format=",c)
        return [(p[1],p[2]) for p in (ln.split("\t") for ln in out.splitlines())
                if p and p[0].startswith("R") and len(p)>=3]
    return _memo(("ren",repo,c),f)

def born_by_rename(repo, birth_sha, path):
    for src,dst in commit_renames(repo,birth_sha):
        if dst==path: return src
    return None

def moved_away(repo, del_sha, path):
    """Si en ese commit la ruta se renombró hacia otra, devuelve el destino (TRASLADO, no baja)."""
    for src,dst in commit_renames(repo,del_sha):
        if src==path: return dst
    return None

def copy_candidate(repo, birth_sha, path):
    """Copia candidata (git -C90% --find-copies-harder). Sólo se REGISTRA: la copia no hereda historia."""
    def f():
        out=git(repo,"show","--name-status","-C90%","--find-copies-harder","--format=",birth_sha)
        for p in (ln.split("\t") for ln in out.splitlines()):
            if p and p[0].startswith("C") and len(p)>=3 and p[2]==path: return p[1]
        return None
    return _memo(("cp",repo,birth_sha,path),f)

def trace_identity(repo, sha, path, max_hops=50):
    """Reconstruye el linaje de 'path' en el corte 'sha', hacia atrás.
       Devuelve dict con: root_path, root_sha, n (vida en la ruta raíz), prev_end
       (None | 'baja' | 'traslado' | 'incertidumbre'), transiciones (cronológicas) y
       segmentos [(ruta, sha_inicio, sha_fin)]. None si no hay alta visible (indeterminado)."""
    cur_path=path; cur_ref=sha; hops=[]
    for _ in range(max_hops):
        ev=path_events_exact(repo,cur_ref,cur_path)
        births=[i for i,e in enumerate(ev) if e[2]=="A"]
        if not births: return None
        bi=births[-1]; b=ev[bi]
        origin=born_by_rename(repo,b[0],cur_path)
        if origin:                                   # continuación del linaje: saltar al origen
            hops.append({"tipo":"renombre","sha":b[0],"fecha":b[1],"origen":origin,"destino":cur_path})
            cur_path=origin; cur_ref=b[0]+"^"; continue
        # ALTA VERDADERA = raíz del linaje
        n=1+sum(1 for e in ev[:bi] if e[2]=="A" and not born_by_rename(repo,e[0],cur_path))
        prev_end=None
        if bi>0:
            last=ev[bi-1]
            if last[2]=="D": prev_end="traslado" if moved_away(repo,last[0],cur_path) else "baja"
            else: prev_end="incertidumbre"
        trans=[{"tipo":"alta","sha":b[0],"fecha":b[1],"origen":"","destino":cur_path}]+list(reversed(hops))
        segs=[]; start=b[0]; p=cur_path
        for h in reversed(hops):
            segs.append((p,start,h["sha"])); p=h["destino"]; start=h["sha"]
        segs.append((p,start,sha))
        return {"root_path":cur_path,"root_sha":b[0],"n":n,"prev_end":prev_end,
                "transiciones":trans,"segmentos":segs}
    die(f"cadena de identidad de más de {max_hops} saltos para {path}; revisar manualmente",3)

def _has_parent(repo, c):
    return _memo(("par",repo,c), lambda: len(git(repo,"rev-list","--parents","-n1",c).split())>1)

def lineage_events(repo, ident):
    """Eventos ADMITIDOS del linaje: commits que tocan la ruta vigente de cada segmento,
       acotados a [inicio, fin] del segmento. Un commit se cuenta UNA vez (conjunto por SHA).
       Historial COMPLETO (--full-history): Git no poda ramas laterales.
       Fusiones (merge) NO cuentan (--no-merges): su cambio ya está en los commits de la rama
       lateral; contarlas duplicaría el mismo cambio. Transiciones de renombre: líneas medidas
       con ambos lados del renombre (-M90%)."""
    ev={}; rename_shas={t["sha"]:t for t in ident["transiciones"] if t["tipo"]=="renombre"}
    for path,start,end in ident["segmentos"]:
        rng=[end] + ([f"^{start}^"] if _has_parent(repo,start) else [])
        raw=git(repo,"log","--full-history","--no-merges","--numstat","-M90%","--format=@@%H|%cI|%aI|%an|%ae|%P",*rng,"--",path)
        cur=None
        for ln in raw.splitlines():
            if ln.startswith("@@"):
                h,ci,ai,an,ae,par=ln[2:].split("|",5)
                ci,ai=iso_norm(ci),iso_norm(ai); cur=h
                if h not in ev:
                    ev[h]={"sha":h,"committer_iso":ci,"author_iso":ai,"autor":an,"email":ae,
                           "padres":par.split(),"merge":len(par.split())>1,"rutas":set(),"add":0,"del":0}
                ev[h]["rutas"].add(path)
            elif ln.strip() and cur and cur not in rename_shas:
                q=ln.split("\t")
                if len(q)>=3 and q[0].isdigit() and q[1].isdigit() and not ev[cur].get("_num_"+path):
                    ev[cur]["add"]+=int(q[0]); ev[cur]["del"]+=int(q[1]); ev[cur]["_num_"+path]=1
    for h,t in rename_shas.items():                  # líneas del renombre con ambos lados
        if h in ev:
            out=git(repo,"diff","--numstat","-M90%",f"{h}^",h,"--",t["origen"],t["destino"])
            a=d=0
            for ln in out.splitlines():
                q=ln.split("\t")
                if len(q)>=3 and q[0].isdigit() and q[1].isdigit(): a+=int(q[0]); d+=int(q[1])
            ev[h]["add"],ev[h]["del"]=a,d
            ev[h]["tipo"]="renombre"; ev[h]["ruta_vigente"]=f"{t['origen']} -> {t['destino']}"
    for h,e in ev.items():
        e.setdefault("tipo","alta" if h==ident["root_sha"] else ("fusion" if e["merge"] else "modificacion"))
        e["rutas"]=sorted(e["rutas"]); e.setdefault("ruta_vigente",";".join(e["rutas"]))
        for k in [k for k in e if k.startswith("_num_")]: del e[k]
    return sorted(ev.values(), key=lambda e:(e["committer_iso"],e["sha"]))

from datetime import date as _date, datetime as _dt, timezone as _tz
def iso_norm(iso):
    """Forma canónica del instante: las versiones recientes de Git escriben UTC como 'Z' y las
       anteriores como '+00:00'. Se normaliza a '+00:00' para que el dato (y su huella) no dependa
       de la versión de Git, y para que Python 3.8 lo pueda leer."""
    iso=iso.strip()
    return iso[:-1]+"+00:00" if iso.endswith("Z") else iso
def _inst(iso):                                   # instante ISO-8601 con zona -> datetime con zona
    return _dt.fromisoformat(iso_norm(iso))
def _cut_instant(repo, sha):
    """Instante COMPLETO del committer del corte, con zona (decision_time), en forma canónica."""
    return _memo(("cut",repo,sha), lambda: iso_norm(git(repo,"show","-s","--format=%cI",sha)))
def _ancestors(repo, sha):
    """Conjunto de commits alcanzables desde el corte (el propio corte y sus ancestros).
       Equivale a 'git merge-base --is-ancestor X corte' == 0 para cada X, en una sola consulta."""
    return _memo(("anc",repo,sha), lambda: set(git(repo,"rev-list",sha).split()))
def path_type(path):
    """A3: clasificación de la ruta."""
    if path.startswith("src/main/java/"): return "produccion"
    if path.startswith("src/test/java/"): return "prueba"
    return "otro"
def _days(a,b):                                   # a,b = 'YYYY-MM-DD' ; devuelve a-b en días
    ya,ma,da=map(int,a.split('-')); yb,mb,db=map(int,b.split('-'))
    return (_date(ya,ma,da)-_date(yb,mb,db)).days

def metrics_from_events(evs, cut_iso):
    """Las 6 métricas a partir de los eventos admitidos (reconstruibles fila por fila).
       days_since_last_change = días de CALENDARIO entre la fecha UTC del instante del corte y la
       fecha UTC del instante de committer del último evento admitido (misma escala temporal)."""
    if not evs: return 0,0,0,0,None,0
    added=sum(e["add"] for e in evs); deleted=sum(e["del"] for e in evs)
    contrib=len(set(e["autor"] for e in evs))
    last=max(evs, key=lambda e:_inst(e["committer_iso"]))
    dsc=(_inst(cut_iso).astimezone(_tz.utc).date()-_inst(last["committer_iso"]).astimezone(_tz.utc).date()).days
    return len(evs),added,deleted,added+deleted,dsc,contrib

def analyze(repo, sha, path):
    """Identidad por linaje/episodio + las 6 métricas del episodio vivo (ver regla arriba)."""
    exists = path_in_tree(repo, sha, path)
    ev = path_events_exact(repo, sha, path)
    empty={"lines_added":"","lines_deleted":"","churn":"","days_since_last_change":"",
           "distinct_contributors":"","prior_commits_follow":"","commit_shas":[],"eventos":[],
           "transiciones":[]}
    if not exists:
        motivo,change="no_nacido","ruta ausente del arbol del corte y sin eventos de esa ruta hasta el corte"
        if ev:
            last=ev[-1]
            if last[2]=="D":
                dst=moved_away(repo,last[0],path)
                motivo,change=("trasladado",f"trasladado a {dst} ({last[0][:12]})") if dst \
                              else ("eliminado",f"baja ({last[0][:12]})")
            else:
                motivo,change="incertidumbre","ultimo evento no es baja"
        return {"path":path,"artifact_id":"","eligibility_status":"no_elegible","motivo":motivo,
                "identity_status":"n/a","episode_id":"","change_type":change,"prior_commits":"",**empty}
    full=_count_follow(repo,sha,path)
    ident=trace_identity(repo,sha,path)
    if ident is None:
        return {"path":path,"artifact_id":path,"eligibility_status":"elegible","motivo":"",
                "identity_status":"indeterminado","episode_id":path+"#ep?",
                "change_type":"indeterminado (sin alta visible)","prior_commits":full,**empty}
    renamed=any(t["tipo"]=="renombre" for t in ident["transiciones"])
    notes=[]
    if ident["n"]>=2 and ident["prev_end"]=="baja":
        identity="indeterminado_reintroduccion"; notes.append("reintroduccion tras baja")
    elif ident["n"]>=2 and ident["prev_end"]=="incertidumbre":
        identity="indeterminado"; notes.append("vida previa sin cierre claro")
    else:
        identity="sustentada_renombre" if renamed else "sustentada"
        if ident["n"]>=2: notes.append("ruta reutilizada tras traslado")
        notes.append("alta")
    if renamed:
        notes.append(f"{sum(1 for t in ident['transiciones'] if t['tipo']=='renombre')} renombre(s) desde {ident['root_path']}")
    cp=copy_candidate(repo,ident["root_sha"],ident["root_path"]) if ident["n"]==1 else None
    if cp: notes.append(f"copia candidata de {cp} (no hereda historia)")
    evs=lineage_events(repo,ident)
    # A3: admisión temporal. Un evento se admite si es el corte o un ancestro suyo Y su instante
    # de committer es <= al del corte. Una contradicción aísla la observación (no se publica como
    # utilizable, no se inventa recencia negativa ni cero).
    cut_iso=_cut_instant(repo,sha); tc=_inst(cut_iso); anc=_ancestors(repo,sha)
    no_anc=[e["sha"] for e in evs if e["sha"] not in anc]
    if no_anc: die(f"evento no ancestro del corte {sha[:12]} para {path}: {no_anc[:3]}",3)
    tarde=[e for e in evs if _inst(e["committer_iso"])>tc]
    if tarde:
        det="; ".join(f"evento {e['sha'][:12]} committer {e['committer_iso']} > corte {sha[:12]} {cut_iso}" for e in tarde)
        return {"path":path,"artifact_id":ident["root_path"],"eligibility_status":"no_elegible",
                "motivo":"fecha_discordante","identity_status":identity,
                "episode_id":f"{ident['root_path']}#ep{ident['n']}","change_type":"fecha discordante: "+det,
                "prior_commits":"",**empty,"prior_commits_follow":full,"eventos":evs,
                "transiciones":ident["transiciones"],"eventos_discordantes":[e["sha"] for e in tarde]}
    pc,add,dele,ch,dsc,contrib=metrics_from_events(evs,cut_iso)
    excl=excluded_events(repo,sha,path,ident,[e["sha"] for e in evs])
    return {"path":path,"artifact_id":ident["root_path"],"eligibility_status":"elegible","motivo":"",
            "identity_status":identity,"episode_id":f"{ident['root_path']}#ep{ident['n']}",
            "change_type":"; ".join(notes),
            "prior_commits":pc, "prior_commits_follow":full,
            "lines_added":add,"lines_deleted":dele,"churn":ch,
            "days_since_last_change":dsc,"distinct_contributors":contrib,
            "commit_shas":sorted(e["sha"] for e in evs),"eventos":evs,"eventos_excluidos":excl,
            "transiciones":ident["transiciones"]}

def follow_events(repo, sha, path, sim="90%"):
    """Eventos que atribuye 'git log --follow -M<sim>' (método HEREDADO); sólo para comparar/explicar."""
    def f():
        raw=git(repo,"log","--follow",f"-M{sim}","--numstat","--format=@@%H|%P|%cI|%aI|%an",sha,"--",path)
        out=[]; cur=None
        for ln in raw.splitlines():
            if ln.startswith("@@"):
                h,par,ci,ai,an=ln[2:].split("|",4)
                cur={"sha":h,"padres":par.split(),"committer_iso":iso_norm(ci),"author_iso":iso_norm(ai),
                     "autor":an,"add":0,"del":0}; out.append(cur)
            elif ln.strip() and cur:
                q=ln.split("\t")
                if len(q)>=3 and q[0].isdigit() and q[1].isdigit(): cur["add"]+=int(q[0]); cur["del"]+=int(q[1])
        return out
    return _memo(("fol",repo,sha,path,sim),f)

def _count_follow(repo, sha, path):
    """Valor HEREDADO (git log --follow -M90%), sólo para comparar contra el método nuevo."""
    return len(follow_events(repo,sha,path,"90%"))

def excluded_events(repo, sha, path, ident, admitted):
    """A4: eventos CANDIDATOS que NO se admiten, con su motivo (para explicar cada diferencia):
       - los que atribuye git log --follow -M90% y no pertenecen al episodio vivo;
       - las fusiones (merge) que Git muestra para las rutas del linaje."""
    adm=set(admitted); out={}; root=ident["root_sha"]; anc_root=_ancestors(repo,root)
    for e in follow_events(repo,sha,path,"90%"):
        if e["sha"] in adm: continue
        if len(e["padres"])>1: mot="fusion: su cambio ya se cuenta en los commits de la rama lateral"
        elif e["sha"] in anc_root:
            mot=f"anterior al alta del episodio vivo ({root[:10]}): pertenece a una vida previa de la ruta"
        else: mot="fuera del linaje reconstruido (sólo lo atribuye git log --follow)"
        out[e["sha"]]={**e,"tipo":"fusion" if len(e["padres"])>1 else
                       ("vida_previa" if mot.startswith("anterior al alta") else "seguimiento_heredado"),
                       "ruta_vigente":"(segun git log --follow)","motivo":mot}
    for p_,start,end in ident["segmentos"]:
        rng=[end] + ([f"^{start}^"] if _has_parent(repo,start) else [])
        raw=git(repo,"log","--full-history","--merges","--format=@@%H|%P|%cI|%aI|%an",*rng,"--",p_)
        for ln in raw.splitlines():
            if not ln.startswith("@@"): continue
            h,par,ci,ai,an=ln[2:].split("|",4)
            if h in adm or h in out: continue
            out[h]={"sha":h,"padres":par.split(),"committer_iso":iso_norm(ci),"author_iso":iso_norm(ai),"autor":an,
                    "add":"","del":"","tipo":"fusion","ruta_vigente":p_,
                    "motivo":"fusion: su cambio ya se cuenta en los commits de la rama lateral"}
    return sorted(out.values(), key=lambda e:(_inst(e["committer_iso"]),e["sha"]))


# ---------- A4: procedencia de cada métrica ----------
METRICAS=["prior_commits","lines_added","lines_deleted","churn","days_since_last_change","distinct_contributors"]
EVENT_HDR=["project_id","artifact_id","episode_id","decision_sha","corte","path_at_decision","event_sha",
           "committer_instant","author_instant","ruta_vigente","padre_usado","tipo_cambio",
           "lines_added","lines_deleted","autor_id","decision","motivo"]

def evidence_and_provenance(project, corte, sha, path, a):
    """evidence_status POR CAMPO (observado/ausente/no_aplicable/no_verificable) y provenance_ref."""
    if a["eligibility_status"]=="elegible" and a["episode_id"].endswith("#ep?"):
        st={m:"ausente" for m in METRICAS}; st["prior_commits"]="no_verificable"
        prov="sin alta visible: prior_commits tomado de git log --follow (no verificable)"
    elif a["eligibility_status"]=="elegible":
        st={m:"observado" for m in METRICAS}
        prov=f"E2_EVENTOS.csv#{project}|{a['artifact_id']}|{a['episode_id']}|{sha}"
    elif a["motivo"] in ("fecha_discordante","incertidumbre"):
        st={m:"no_verificable" for m in METRICAS}
        prov=f"E2_EVENTOS.csv#{project}|{a['artifact_id']}|{a['episode_id']}|{sha} (observacion aislada: {a['motivo']})"
    else:   # no_nacido / eliminado / trasladado: la ruta no está en el árbol del corte
        st={m:"no_aplicable" for m in METRICAS}
        prov=f"E2_UNIVERSO_{corte}.csv: ruta ausente del arbol de {sha[:12]} ({a['motivo']}"+ \
             (f"; {a['change_type']})" if a.get("change_type") else ")")
    return ";".join(f"{m}={st[m]}" for m in METRICAS), prov

def event_rows(project, corte, sha, path, a):
    """Filas de E2_EVENTOS.csv: eventos INCLUIDOS en las métricas y candidatos EXCLUIDOS, con motivo."""
    rows=[]; key=[project,a["artifact_id"],a["episode_id"],sha,corte,path]
    aislada=a["eligibility_status"]!="elegible"
    tarde=set(a.get("eventos_discordantes",[]))
    for e in a.get("eventos",[]):
        padre=e["padres"][0] if e.get("padres") else "sin padre (commit raiz)"
        if aislada:
            dec,mot="excluido","instante de committer posterior al corte" if e["sha"] in tarde \
                    else f"observacion aislada ({a['motivo']})"
        else:
            dec,mot="incluido",{"alta":"alta verdadera: inicio del episodio",
                                "renombre":"renombre del linaje (similitud >= 90 %): continuidad",
                                "modificacion":"cambio del archivo dentro del episodio"}.get(e["tipo"],e["tipo"])
        rows.append(key+[e["sha"],e["committer_iso"],e["author_iso"],e.get("ruta_vigente",""),padre,e["tipo"],
                         e["add"],e["del"],e["autor"],dec,mot])
    for e in a.get("eventos_excluidos",[]):
        padre=("fusion: "+" ".join(x[:12] for x in e["padres"])) if len(e["padres"])>1 else \
              (e["padres"][0] if e["padres"] else "sin padre (commit raiz)")
        rows.append(key+[e["sha"],e["committer_iso"],e["author_iso"],e["ruta_vigente"],padre,e["tipo"],
                         e["add"],e["del"],e["autor"],"excluido",e["motivo"]])
    return rows

def reconstruct(dataset_rows, event_rows_):
    """Reconstruye las seis métricas de cada fila elegible SÓLO con sus eventos incluidos.
       Devuelve lista de discrepancias (vacía = todo cuadra)."""
    from collections import defaultdict
    grp=defaultdict(list)
    for e in event_rows_:
        if e["decision"]=="incluido":
            grp[(e["project_id"],e["artifact_id"],e["episode_id"],e["decision_sha"])].append(e)
    bad=[]
    for r in dataset_rows:
        if r["eligibility_status"]!="elegible" or r["episode_id"].endswith("#ep?"): continue
        k=(r["project_id"],r["artifact_id"],r["episode_id"],r["decision_sha"]); evs=grp.get(k,[])
        shas={e["event_sha"] for e in evs}
        if len(shas)!=len(evs): bad.append(f"{r['path_at_decision']}@{r['decision_sha'][:8]}: evento duplicado")
        if not evs: bad.append(f"{r['path_at_decision']}@{r['decision_sha'][:8]}: sin eventos incluidos"); continue
        add=sum(int(e["lines_added"]) for e in evs); dele=sum(int(e["lines_deleted"]) for e in evs)
        last=max(evs,key=lambda e:_inst(e["committer_instant"]))
        dias=(_inst(r["decision_time"]).astimezone(_tz.utc).date()
              -_inst(last["committer_instant"]).astimezone(_tz.utc).date()).days
        calc={"prior_commits":len(shas),"lines_added":add,"lines_deleted":dele,"churn":add+dele,
              "days_since_last_change":dias,"distinct_contributors":len({e["autor_id"] for e in evs})}
        for m,v in calc.items():
            if str(v)!=str(r[m]): bad.append(f"{r['path_at_decision']}@{r['decision_sha'][:8]} {m}: dataset={r[m]} eventos={v}")
        if int(r["churn"])!=int(r["lines_added"])+int(r["lines_deleted"]):
            bad.append(f"{r['path_at_decision']}@{r['decision_sha'][:8]}: churn != added+deleted")
    return bad

def verify_run_dir(run_dir):
    """Verificación SIN Git de una carpeta de resultados: reconstrucción de métricas desde
       E2_EVENTOS.csv y cruce dataset <-> registro de identidad (ambos sentidos, sin duplicados)."""
    import csv as _csv
    rd=lambda f: list(_csv.DictReader(open(os.path.join(run_dir,f),encoding="utf-8")))
    ds=rd("E2_DATASET_CONTRATO.csv"); ev=rd("E2_EVENTOS.csv"); reg=rd("E2_REGISTRO_IDENTIDAD.csv")
    bad=reconstruct(ds,ev)
    kd=[(r["project_id"],r["artifact_id"],r["episode_id"],r["decision_sha"]) for r in ds if r["eligibility_status"]=="elegible"]
    kr=[(r["project_id"],r["artifact_id"],r["episode_id"],r["decision_sha"]) for r in reg]
    if len(set(kd))!=len(kd): bad.append("claves duplicadas en el dataset")
    if len(set(kr))!=len(kr): bad.append("claves duplicadas en el registro de identidad")
    if set(kd)-set(kr): bad.append(f"en dataset y no en registro: {sorted(set(kd)-set(kr))[:3]}")
    if set(kr)-set(kd): bad.append(f"en registro y no en dataset: {sorted(set(kr)-set(kd))[:3]}")
    return bad

def verificar(run_dir):
    bad=verify_run_dir(run_dir)
    import csv as _csv
    n=sum(1 for r in _csv.DictReader(open(os.path.join(run_dir,"E2_DATASET_CONTRATO.csv"),encoding="utf-8"))
          if r["eligibility_status"]=="elegible")
    if bad:
        print("VERIFICACION: FALLA"); [print("  -",b) for b in bad]; return 1
    print(f"VERIFICACION: OK - {n} filas elegibles reconstruidas desde E2_EVENTOS.csv (6 metricas) y "
          f"claves dataset = registro de identidad, sin duplicados.")
    return 0

# ---------- A1: ejecución con staging -> promote ----------
def sha256_full(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(8192),b""): h.update(b)
    return h.hexdigest()
def code_identity():
    """SHA-256 del script ejecutado + commit del repositorio del código y si el script difiere de él."""
    me=os.path.abspath(__file__); d=os.path.dirname(me)
    info={"script":"scripts/"+os.path.basename(me),"sha256":sha256_full(me),
          "commit":"desconocido (no es un repositorio Git)","modificado_respecto_al_commit":None}
    r=git_raw(d,"rev-parse","HEAD")
    if r.returncode==0:
        info["commit"]=r.stdout.strip()
        st=git_raw(d,"status","--porcelain","--",me).stdout.strip()
        info["modificado_respecto_al_commit"]=bool(st)
    return info

def write_csv(path, header, rows):
    import csv
    with open(path,"w",newline="",encoding="utf-8") as f:
        w=csv.writer(f, lineterminator="\n")   # LF siempre: mismas huellas en Windows y Linux
        w.writerow(header); w.writerows(rows)

def run(repo, cortes_json, focus_sel, outdir):
    """A3: universo elegible por corte (todo el árbol). A2/A4: detalle de identidad y
       prior_commits para la selección de enfoque (casos de desarrollo/regresión)."""
    ensure_repo(repo)
    cfg = json.load(open(cortes_json, encoding="utf-8"))
    if not isinstance(cfg,dict) or not cfg.get("project_id") or "cortes" not in cfg:
        die("configuración inválida: se requiere {\"project_id\": ..., \"cortes\": {...}} "
            "(el project_id NO se toma del nombre de la carpeta)",2)
    project=str(cfg["project_id"]); cortes=cfg["cortes"]
    if not cortes: die("plan de cortes vacío: no hay cortes que generar (insumo incompleto)",2)
    resolved={name: resolve_cut(repo, spec.get("tag") or spec.get("sha"), spec.get("sha"))
              for name,spec in cortes.items()}
    focus=[l.strip() for l in open(focus_sel, encoding="utf-8") if l.strip()]
    if not focus: die("selección de enfoque vacía: no hay rutas que analizar (insumo incompleto)",2)
    dup=sorted({p for p in focus if focus.count(p)>1})
    if dup: die(f"rutas duplicadas en la selección (clave en conflicto, no se publica): {dup}",2)
    staging = tempfile.mkdtemp(prefix="stg_")
    try:
        manifest={"esquema_manifiesto":"2","project_id":project,
                  "codigo":code_identity(),
                  "configuracion":{"archivo":os.path.basename(cortes_json),"sha256":sha256_full(cortes_json),"contenido":cfg},
                  "seleccion":{"archivo":os.path.basename(focus_sel),"sha256":sha256_full(focus_sel),"rutas":len(focus)},
                  "comando":f"run <LANG_REPO> {os.path.basename(cortes_json)} {os.path.basename(focus_sel)} <DESTINO>",
                  "reglas":{"identidad":"linajes y episodios: alta verdadera, renombres >= 90 %, traslado vs baja; una reintroduccion o ruta reutilizada abre episodio nuevo y no hereda historia",
                            "eventos":"historial completo (--full-history) acotado a cada segmento del linaje; fusiones excluidas; un commit cuenta una vez",
                            "temporal":"evento admitido si es ancestro del corte y su instante de committer es <= al del corte (UTC)",
                            "recencia":"dias de calendario entre las fechas UTC del corte y del ultimo evento admitido",
                            "colaboradores":"nombre de autor tal como aparece en el commit"},
                  "nota_cohorte":"las 30 rutas son cohorte de desarrollo/regresion (no muestra confirmatoria); el universo se deriva del arbol de cada corte",
                  "cortes":{},"salidas":{},
                  "ejecucion":{"nota":"datos propios de esta ejecucion: NO se comparan entre ejecuciones",
                               "fecha_utc":_dt.now(_tz.utc).replace(microsecond=0).isoformat(),
                               "python":sys.version.split()[0],
                               "git":git_raw(".","--version").stdout.strip(),
                               "argv":[os.path.basename(sys.argv[0])]+sys.argv[1:],
                               "repo_local":os.path.abspath(repo),"destino_local":os.path.abspath(outdir)}}
        # A3: universo por corte (rápido: todo el árbol)
        for name,sha in resolved.items():
            uni = universe(repo, sha)
            write_csv(os.path.join(staging,f"E2_UNIVERSO_{name}.csv"),
                      ["corte","decision_sha","path_at_decision","tipo","en_arbol"],
                      [[name,sha,p,path_type(p),"SI"] for p in uni])
            tipos=[path_type(p) for p in uni]
            manifest["cortes"][name]={"tag":cortes[name].get("tag"),"sha":sha,
                                      "decision_time":_cut_instant(repo,sha),
                                      "universo_java":len(uni),"produccion":tipos.count("produccion"),
                                      "pruebas":tipos.count("prueba"),"otros":tipos.count("otro")}
        # A4: dataset E2 completo (formato de contrato) + diferencias vs método heredado, por corte
        hdr=["project_id","artifact_id","episode_id","path_at_decision","decision_sha","decision_time",
             "eligibility_status","motivo","identity_status","change_type",
             "prior_commits","lines_added","lines_deleted","churn","days_since_last_change",
             "distinct_contributors","prior_commits_follow_heredado","evidence_status","provenance_ref"]
        detail=[]; difs=[]; ev_rows=[]
        for name,sha in resolved.items():
            cut_iso=_cut_instant(repo,sha)
            for p in focus:
                a=analyze(repo, sha, p)
                es,prov=evidence_and_provenance(project,name,sha,p,a)
                detail.append([project,a["artifact_id"],a["episode_id"],p,sha,cut_iso,
                               a["eligibility_status"],a["motivo"],a["identity_status"],a["change_type"],
                               a["prior_commits"],a["lines_added"],a["lines_deleted"],a["churn"],
                               a["days_since_last_change"],a["distinct_contributors"],a["prior_commits_follow"],
                               es,prov])
                ev_rows.extend(event_rows(project,name,sha,p,a))
                if a["eligibility_status"]=="elegible" and a["prior_commits"]!=a["prior_commits_follow"]:
                    difs.append([name,sha,p,a["identity_status"],a["prior_commits"],a["prior_commits_follow"],
                                 int(a["prior_commits_follow"])-int(a["prior_commits"])])
        check_keys(detail)          # A2: clave completa y única; si hay conflicto NO se publica
        write_csv(os.path.join(staging,"E2_DATASET_CONTRATO.csv"), hdr, detail)
        write_csv(os.path.join(staging,"E2_DIFERENCIAS_vs_HEREDADO.csv"),
                  ["corte","decision_sha","path_at_decision","identity_status",
                   "prior_commits_nuevo","prior_commits_heredado","sobre_atribucion"], difs)
        # clave + registro de identidad que consume Yatana (E3)
        write_csv(os.path.join(staging,"E2_REGISTRO_IDENTIDAD.csv"),
                  ["project_id","artifact_id","episode_id","decision_sha","path_at_decision","identity_status"],
                  [[r[0],r[1],r[2],r[4],r[3],r[8]] for r in detail if r[6]=="elegible"])
        if os.environ.get("SPRINT3_SIMULAR_EVENTOS_ALTERADOS")=="1":   # SOLO para la autoprueba A4/A5
            ev_rows=[list(r) for r in ev_rows]
            for r in ev_rows:
                if r[EVENT_HDR.index("decision")]=="incluido":
                    r[EVENT_HDR.index("lines_added")]=int(r[EVENT_HDR.index("lines_added")])+1; break
        write_csv(os.path.join(staging,"E2_EVENTOS.csv"), EVENT_HDR, ev_rows)
        # invariante: fila elegible nunca con prior_commits<1
        bad=[r for r in detail if r[6]=="elegible" and (r[10]=="" or int(r[10])<1)]
        if bad: die(f"invariante: filas elegibles con prior_commits<1: {[(r[0],r[3]) for r in bad]}",3)
        # A4: antes de publicar, reconstruir las seis métricas SÓLO desde E2_EVENTOS.csv y cruzar
        # en ambos sentidos el dataset con el registro de identidad. Cualquier discrepancia bloquea.
        problemas=verify_run_dir(staging)
        if problemas: die("verificación A4 fallida (no se publica): "+" | ".join(problemas[:5]),3)
        for f in sorted(os.listdir(staging)):
            manifest["salidas"][f]=sha256_full(os.path.join(staging,f))
        with open(os.path.join(staging,"RUN_MANIFEST.json"),"w",encoding="utf-8",newline="\n") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False); f.write("\n")   # sin su propia huella
        # A1: promoción ATÓMICA. La salida válida previa se conserva hasta que la nueva
        # esté completa; si la activación falla, se restaura la previa (nunca se queda sin salida).
        os.makedirs(outdir, exist_ok=True)
        run_dir=os.path.join(outdir,"run"); new_dir=run_dir+".new"; bak_dir=run_dir+".bak"
        if os.path.isdir(new_dir): shutil.rmtree(new_dir)
        shutil.move(staging, new_dir)                      # nueva salida lista, aún no activa
        if os.path.isdir(bak_dir): shutil.rmtree(bak_dir)
        if os.path.isdir(run_dir): os.rename(run_dir, bak_dir)   # preserva la válida previa
        try:
            if os.environ.get("SPRINT3_SIMULAR_FALLA_ACTIVACION")=="1":   # SOLO para la autoprueba A1/A5
                raise OSError("falla simulada justo al activar los resultados")
            os.rename(new_dir, run_dir)                     # activación
        except Exception as e:
            if os.path.isdir(bak_dir): os.rename(bak_dir, run_dir)   # restaura la previa
            shutil.rmtree(new_dir, ignore_errors=True)               # no deja la salida a medias
            die(f"fallo al activar la nueva salida; se conservó la salida válida anterior: {e}",3)
        shutil.rmtree(bak_dir, ignore_errors=True)
        print(f"OK: promovido {run_dir}; cortes={list(resolved)}; enfoque={len(focus)} archivos x {len(resolved)} cortes.")
        return 0
    except SystemExit:
        shutil.rmtree(staging, ignore_errors=True); raise

# ---------- Repositorio de prueba controlado (en Python, sin depender de bash) ----------
def build_fixture_py(dest):
    """Crea un repositorio Git CONTROLADO con historia conocida, de forma determinista y
       multiplataforma (no depende de build_fixture.sh ni de saltos de línea LF/CRLF)."""
    if os.path.isdir(dest): shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    def g(*args, date=None):
        env=dict(os.environ)
        if date:
            env["GIT_AUTHOR_DATE"]=env["GIT_COMMITTER_DATE"]=f"{date}T12:00:00-06:00"
        r=subprocess.run(["git","-C",dest,*args],capture_output=True,encoding="utf-8",errors="replace",env=env)
        if r.returncode!=0: die(f"fixture: git {' '.join(args)} -> {r.stderr.strip()[:160]}",4)
    def w(name, text):
        with open(os.path.join(dest,name),"w",newline="\n") as f: f.write(text)
    g("init","-q"); g("config","user.name","Fixture Bot"); g("config","user.email","fixture@example.com")
    g("config","commit.gpgsign","false")
    w("Alpha.java","class Alpha {}\n"); w("Beta.java","class Beta { int a; }\n")
    g("add","Alpha.java","Beta.java"); g("commit","-q","-m","c1: alta de Alpha y Beta", date="2020-01-01"); g("tag","cut-T1")
    g("mv","Alpha.java","Gamma.java"); w("Beta.java","class Beta { int a; int b; }\n")
    g("add","-A"); g("commit","-q","-m","c2: rename Alpha->Gamma; modifica Beta", date="2020-02-01")
    w("Delta.java","class Delta {}\n"); g("rm","-q","Beta.java")
    g("add","-A"); g("commit","-q","-m","c3: alta de Delta; baja de Beta", date="2020-03-01"); g("tag","cut-T2")
    w("Gamma.java","class Gamma { void x(){} }\n"); w("Beta.java","class Beta { String s; }\n")
    g("add","-A"); g("commit","-q","-m","c4: modifica Gamma; reintroduce Beta", date="2020-04-01"); g("tag","cut-T3")

# ---------- A2: historias pequeñas controladas (anexo Sprint 3A, sección 3) ----------
def _mkrepo(dest):
    """Repositorio temporal determinista (mismas fechas/autor => mismos SHA en cualquier equipo)."""
    if os.path.isdir(dest): shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    def g(*args, date=None):
        env=dict(os.environ)
        if date: env["GIT_AUTHOR_DATE"]=env["GIT_COMMITTER_DATE"]=f"{date}T12:00:00-06:00"
        r=subprocess.run(["git","-C",dest,*args],capture_output=True,encoding="utf-8",errors="replace",env=env)
        if r.returncode!=0: die(f"historia: git {' '.join(args)} -> {r.stderr.strip()[:160]}",4)
        return r.stdout.strip()
    def w(name,text):
        with open(os.path.join(dest,name),"w",newline="\n") as f: f.write(text)
    def rm(name): os.remove(os.path.join(dest,name))
    def commit(msg,date,adate=None,hora="12:00:00",zona="-06:00"):
        """date = fecha de committer; adate = fecha de autor (si difiere)."""
        g("add","-A")
        env=dict(os.environ); env["GIT_COMMITTER_DATE"]=f"{date}T{hora}{zona}"
        env["GIT_AUTHOR_DATE"]=f"{adate or date}T{hora}{zona}"
        r=subprocess.run(["git","-C",dest,"commit","-q","-m",msg],capture_output=True,encoding="utf-8",errors="replace",env=env)
        if r.returncode!=0: die(f"historia: commit -> {r.stderr.strip()[:160]}",4)
        return g("rev-parse","HEAD")
    g("init","-q"); g("config","user.name","Fixture Bot"); g("config","user.email","fixture@example.com")
    g("config","commit.gpgsign","false"); g("config","core.autocrlf","false")
    return g,w,rm,commit

A1_TXT="class A {\n  int primero;\n  int uno = 1;\n}\n"
A2_TXT="class A {\n  String segundo;\n  double dos = 2.0;\n  long extra;\n}\n"

def build_a2_histories(base):
    """Construye las historias del anexo y devuelve, por caso, el repo, sus cortes y lo ESPERADO
       (definido a mano ANTES de ejecutar el extractor)."""
    H={}
    # 1) Tres vidas: alta -> baja -> alta distinta -> baja -> tercera alta
    d=os.path.join(base,"tres_vidas"); g,w,rm,c=_mkrepo(d)
    w("A.java","class A {\n  int vida = 1;\n}\n");                         v1=c("c1: alta 1 de A","2021-01-01")
    rm("A.java");                                                           b1=c("c2: baja 1 de A","2021-01-02")
    w("A.java","class A {\n  String vida = \"dos\";\n  long x;\n}\n");     v2=c("c3: alta 2 de A (contenido distinto)","2021-01-03")
    rm("A.java");                                                           b2=c("c4: baja 2 de A","2021-01-04")
    w("A.java","class A {\n  double vida3;\n  char c;\n  boolean b;\n}\n"); v3=c("c5: alta 3 de A","2021-01-05")
    H["tres_vidas"]={"repo":d,"cortes":{"V1":v1,"B1":b1,"V2":v2,"B2":b2,"V3":v3},"esperado":[
        ("V1","A.java",{"identity_status":"sustentada","episode_id":"A.java#ep1","prior_commits":1,"commit_shas":[v1]}),
        ("B1","A.java",{"eligibility_status":"no_elegible","motivo":"eliminado"}),
        ("V2","A.java",{"identity_status":"indeterminado_reintroduccion","episode_id":"A.java#ep2","prior_commits":1,"commit_shas":[v2]}),
        ("B2","A.java",{"eligibility_status":"no_elegible","motivo":"eliminado"}),
        ("V3","A.java",{"identity_status":"indeterminado_reintroduccion","episode_id":"A.java#ep3","prior_commits":1,"commit_shas":[v3]})]}
    # 2) Renombres encadenados: alta A -> A a B -> B a C -> C vuelve a A
    d=os.path.join(base,"renombres_encadenados"); g,w,rm,c=_mkrepo(d)
    w("A.java",A1_TXT);  r1=c("c1: alta de A","2021-02-01")
    g("mv","A.java","B.java"); r2=c("c2: A pasa a B","2021-02-02")
    g("mv","B.java","C.java"); r3=c("c3: B pasa a C","2021-02-03")
    g("mv","C.java","A.java"); r4=c("c4: C vuelve a A","2021-02-04")
    H["renombres_encadenados"]={"repo":d,"cortes":{"TB":r2,"TC":r3,"TA":r4},"esperado":[
        ("TB","B.java",{"identity_status":"sustentada_renombre","episode_id":"A.java#ep1","prior_commits":2}),
        ("TC","C.java",{"identity_status":"sustentada_renombre","episode_id":"A.java#ep1","prior_commits":3,"commit_shas":sorted([r1,r2,r3])}),
        ("TA","A.java",{"identity_status":"sustentada_renombre","episode_id":"A.java#ep1","prior_commits":4,"commit_shas":sorted([r1,r2,r3,r4])}),
        ("TA","C.java",{"eligibility_status":"no_elegible","motivo":"trasladado"})]}
    # 3) Ruta anterior: tras A -> B, se consultan ambas rutas en ese corte
    d=os.path.join(base,"ruta_anterior"); g,w,rm,c=_mkrepo(d)
    w("A.java",A1_TXT); a1=c("c1: alta de A","2021-03-01")
    g("mv","A.java","B.java"); a2=c("c2: A se traslada a B","2021-03-02")
    H["ruta_anterior"]={"repo":d,"cortes":{"T":a2},"esperado":[
        ("T","A.java",{"eligibility_status":"no_elegible","motivo":"trasladado","change_type_contiene":"trasladado a B.java"}),
        ("T","B.java",{"identity_status":"sustentada_renombre","episode_id":"A.java#ep1","prior_commits":2,"commit_shas":sorted([a1,a2])})]}
    # 4) Copia: se crea A y después se copia su contenido en B conservando A
    d=os.path.join(base,"copia"); g,w,rm,c=_mkrepo(d)
    w("A.java",A1_TXT); k1=c("c1: alta de A","2021-04-01")
    w("B.java",A1_TXT); k2=c("c2: copia de A en B (A se conserva)","2021-04-02")
    H["copia"]={"repo":d,"cortes":{"T":k2},"esperado":[
        ("T","A.java",{"identity_status":"sustentada","episode_id":"A.java#ep1","prior_commits":1,"commit_shas":[k1]}),
        ("T","B.java",{"identity_status":"sustentada","episode_id":"B.java#ep1","prior_commits":1,"commit_shas":[k2],
                       "change_type_contiene":"copia candidata de A.java"})]}
    # 5) Reutilización de rutas: A -> mueve A a B -> crea otro A -> mueve el segundo A a D -> devuelve B a A
    d=os.path.join(base,"reutilizacion_rutas"); g,w,rm,c=_mkrepo(d)
    w("A.java",A1_TXT); u1=c("c1: alta del primer A","2021-05-01")
    g("mv","A.java","B.java"); u2=c("c2: mueve A a B","2021-05-02")
    w("A.java",A2_TXT); u3=c("c3: crea otro A (contenido distinto)","2021-05-03")
    g("mv","A.java","D.java"); u4=c("c4: mueve el segundo A a D","2021-05-04")
    g("mv","B.java","A.java"); u5=c("c5: devuelve B a A","2021-05-05")
    H["reutilizacion_rutas"]={"repo":d,"cortes":{"T":u5},"esperado":[
        ("T","A.java",{"identity_status":"sustentada_renombre","episode_id":"A.java#ep1","prior_commits":3,"commit_shas":sorted([u1,u2,u5])}),
        ("T","D.java",{"identity_status":"sustentada_renombre","episode_id":"A.java#ep2","prior_commits":2,"commit_shas":sorted([u3,u4]),
                       "change_type_contiene":"ruta reutilizada tras traslado"})]}
    return H

def check_expected(a, exp):
    """Compara lo observado contra lo esperado. Devuelve lista de discrepancias (vacía = cumple)."""
    bad=[]
    for k,v in exp.items():
        if k=="change_type_contiene":
            if v not in a.get("change_type",""): bad.append(f"change_type sin '{v}'")
        elif a.get(k)!=v: bad.append(f"{k}: esperado {v} / observado {a.get(k)}")
    return bad

def eval_a2(H, project_id="fixture"):
    """Ejecuta el extractor sobre cada historia. Filas de evidencia + verificación de claves distintas."""
    rows=[]
    for caso,h in H.items():
        for corte,ruta,exp in h["esperado"]:
            sha=h["cortes"][corte]; a=analyze(h["repo"],sha,ruta)
            bad=check_expected(a,exp)
            rows.append({"caso":caso,"corte":corte,"decision_sha":sha,"ruta":ruta,"project_id":project_id,
                         "artifact_id":a["artifact_id"],"episode_id":a["episode_id"],
                         "eligibility_status":a["eligibility_status"],"motivo":a["motivo"],
                         "identity_status":a["identity_status"],"prior_commits":a["prior_commits"],
                         "shas_incluidos":";".join(s[:10] for s in a["commit_shas"]),
                         "razon":a["change_type"],
                         "esperado":"; ".join(f"{k}={v if k!='commit_shas' else ';'.join(s[:10] for s in v)}" for k,v in exp.items()),
                         "estado":"cumple" if not bad else "falla","detalle":"; ".join(bad)})
    return rows

def a2_rows_by(rows, caso, corte, ruta):
    return [r for r in rows if r["caso"]==caso and r["corte"]==corte and r["ruta"]==ruta][0]

def check_keys(rows):
    """A2: cada fila elegible con clave COMPLETA y ÚNICA (project, artifact, episode, decision_sha).
       rows: listas con el orden de E2_DATASET_CONTRATO. Si hay conflicto -> NO se publica."""
    keys=[(r[0],r[1],r[2],r[4]) for r in rows if r[6]=="elegible"]
    incompletas=[k for k in keys if any(x in ("",None) for x in k)]
    if incompletas: die(f"claves incompletas (no se publica): {incompletas[:5]}",3)
    vistos={}; conflictos=[]
    for r in rows:
        if r[6]!="elegible": continue
        k=(r[0],r[1],r[2],r[4])
        if k in vistos: conflictos.append((k,vistos[k],r[3]))
        else: vistos[k]=r[3]
    if conflictos:
        die("conflicto de claves: dos rutas comparten clave (caso pendiente, no se publica): "
            + "; ".join(f"{k[1]}|{k[2]}|{k[3][:12]} <- {p1} y {p2}" for k,p1,p2 in conflictos[:5]),3)
    return True

def casos(outdir, lang_repo=None):
    """Evidencia A2: construye las historias, ejecuta el extractor y escribe
       casos_identidad.csv + la secuencia de commits de cada historia."""
    os.makedirs(outdir, exist_ok=True)
    base=os.path.join(tempfile.mkdtemp(prefix="hist_"),"h")
    H=build_a2_histories(base); rows=eval_a2(H)
    hist_dir=os.path.join(outdir,"historias"); os.makedirs(hist_dir, exist_ok=True)
    for caso,h in H.items():
        log=git(h["repo"],"log","--reverse","-M90%","--name-status","--format=%n%H %cs %s")
        cortes="\n".join(f"corte {k} = {v}" for k,v in h["cortes"].items())
        with open(os.path.join(hist_dir,f"{caso}.txt"),"w",encoding="utf-8",newline="\n") as f:
            f.write(f"# Historia '{caso}' (reproducible: scripts/sprint3_e2.py casos <salida>)\n{cortes}\n{log}\n")
    # estabilidad: mismo proyecto y SHA => mismas claves, sin importar el orden ni la carpeta
    h=H["reutilizacion_rutas"]; sha=h["cortes"]["T"]
    otro=os.path.join(tempfile.mkdtemp(prefix="otra_carpeta_"),"clon")
    subprocess.run(["git","clone","-q",h["repo"],otro],check=True)
    k1=[(analyze(h["repo"],sha,p)["artifact_id"],analyze(h["repo"],sha,p)["episode_id"]) for p in ["A.java","D.java"]]
    k2=[(analyze(otro,sha,p)["artifact_id"],analyze(otro,sha,p)["episode_id"]) for p in ["D.java","A.java"]]
    ok=sorted(k1)==sorted(k2) and len(set(k1))==2
    rows.append({"caso":"estabilidad","corte":"T","decision_sha":sha,"ruta":"A.java,D.java (orden invertido y otra carpeta)",
                 "project_id":"fixture","artifact_id":"","episode_id":" | ".join(f"{a}->{e}" for a,e in sorted(k2)),
                 "eligibility_status":"","motivo":"","identity_status":"","prior_commits":"","shas_incluidos":"",
                 "razon":"claves iguales en ambas pruebas y distintas entre A y D","esperado":"mismas claves",
                 "estado":"cumple" if ok else "falla","detalle":""})
    if lang_repo:      # caso real: FailableFunctionsTest.java -> FailableTest.java (fuera de las 30 rutas)
        T3=resolve_cut(lang_repo,"rel/commons-lang-3.18.0"); T4=resolve_cut(lang_repo,"rel/commons-lang-3.19.0")
        old="src/test/java/org/apache/commons/lang3/function/FailableFunctionsTest.java"
        new="src/test/java/org/apache/commons/lang3/function/FailableTest.java"
        a3=analyze(lang_repo,T3,old); a4o=analyze(lang_repo,T4,old); a4n=analyze(lang_repo,T4,new)
        cont= a3["episode_id"]==a4n["episode_id"] and a4o["motivo"]=="trasladado"
        for corte,sha_c,ruta,a in (("T3",T3,old,a3),("T4",T4,old,a4o),("T4",T4,new,a4n)):
            rows.append({"caso":"real_FailableFunctionsTest","corte":corte,"decision_sha":sha_c,"ruta":ruta,
                         "project_id":"commons-lang","artifact_id":a["artifact_id"],"episode_id":a["episode_id"],
                         "eligibility_status":a["eligibility_status"],"motivo":a["motivo"],
                         "identity_status":a["identity_status"],"prior_commits":a["prior_commits"],
                         "shas_incluidos":f"{len(a['commit_shas'])} commits","razon":a["change_type"],
                         "esperado":"continuidad: mismo episodio en T3 (ruta vieja) y T4 (ruta nueva); ruta vieja trasladada en T4",
                         "estado":"cumple" if cont else "falla","detalle":""})
    cols=["caso","corte","decision_sha","ruta","project_id","artifact_id","episode_id","eligibility_status","motivo",
          "identity_status","prior_commits","shas_incluidos","razon","esperado","estado","detalle"]
    write_csv(os.path.join(outdir,"casos_identidad.csv"), cols, [[r[c] for c in cols] for r in rows])
    fallas=[r for r in rows if r["estado"]!="cumple"]
    print(f"casos A2: {len(rows)-len(fallas)}/{len(rows)} cumplen -> {os.path.join(outdir,'casos_identidad.csv')}")
    return 1 if fallas else 0


# ---------- A3: historias temporales controladas (anexo Sprint 3A, sección 4) ----------
def build_a3_histories(base):
    H={}
    # 1) Fecha discordante: A con autor día 1 y committer día 5; descendiente que sólo toca B = corte (día 3)
    d=os.path.join(base,"fecha_discordante"); g,w,rm,c=_mkrepo(d)
    w("A.java","class A {}\n"); f1=c("c1: cambio de A (autor dia 1, committer dia 5)","2021-06-05",adate="2021-06-01")
    w("B.java","class B {}\n"); f2=c("c2: descendiente que solo toca B; corte = dia 3","2021-06-03")
    H["fecha_discordante"]={"repo":d,"cortes":{"T":f2},"shas":{"c1":f1,"c2":f2}}
    # 2) Rama lateral NO fusionada con un cambio anterior al corte
    d=os.path.join(base,"rama_lateral"); g,w,rm,c=_mkrepo(d)
    w("A.java","class A {}\n"); l1=c("c1: alta de A","2021-07-01")
    principal=g("rev-parse","--abbrev-ref","HEAD")
    g("checkout","-q","-b","lateral"); w("A.java","class A { int lateral; }\n"); l2=c("c2: cambio de A en rama lateral (no se fusiona)","2021-07-02")
    g("checkout","-q",principal); w("B.java","class B {}\n"); l3=c("c3: solo toca B; corte","2021-07-03")
    H["rama_lateral"]={"repo":d,"cortes":{"T":l3},"shas":{"c1":l1,"c2":l2,"c3":l3}}
    # 3) Re-ejecución as-of: corte con A presente; después se elimina A y se crea B
    d=os.path.join(base,"reejecucion_asof"); g,w,rm,c=_mkrepo(d)
    os.makedirs(os.path.join(d,"src/main/java"),exist_ok=True); os.makedirs(os.path.join(d,"src/test/java"),exist_ok=True)
    w("src/main/java/A.java","class A {}\n"); w("src/test/java/ATest.java","class ATest {}\n")
    s1=c("c1: alta de A (produccion) y ATest (prueba); corte","2021-08-01")
    H["reejecucion_asof"]={"repo":d,"cortes":{"T":s1},"shas":{"c1":s1},"g":g,"w":w,"rm":rm,"c":c}
    # 4) Recencia en una misma escala (UTC): evento 20:00 -06:00 del día 1 (= 02:00 UTC del día 2),
    #    corte 03:00 UTC del día 2. En UTC ambos son el día 2 -> 0 días (con fechas locales saldría 1).
    d=os.path.join(base,"recencia_utc"); g,w,rm,c=_mkrepo(d)
    w("A.java","class A {}\n"); u1=c("c1: alta de A a las 20:00 -06:00 del dia 1","2021-09-01",hora="20:00:00",zona="-06:00")
    w("B.java","class B {}\n"); u2=c("c2: corte a las 03:00 UTC del dia 2","2021-09-02",hora="03:00:00",zona="+00:00")
    H["recencia_utc"]={"repo":d,"cortes":{"T":u2},"shas":{"c1":u1,"c2":u2}}
    # 5) Rama lateral que SÍ se fusiona: el cambio lateral cuenta una vez; el commit de fusión no se suma
    d=os.path.join(base,"fusion"); g,w,rm,c=_mkrepo(d)
    w("A.java","class A {}\n"); m1=c("c1: alta de A","2021-11-01")
    principal=g("rev-parse","--abbrev-ref","HEAD")
    g("checkout","-q","-b","lateral"); w("A.java","class A { int lateral; }\n"); m2=c("c2: cambio de A en rama lateral","2021-11-02")
    g("checkout","-q",principal); w("B.java","class B {}\n"); m3=c("c3: solo toca B","2021-11-03")
    g("merge","-q","--no-ff","-m","c4: fusion de la rama lateral","lateral",date="2021-11-04"); m4=g("rev-parse","HEAD")
    H["fusion"]={"repo":d,"cortes":{"T":m4},"shas":{"c1":m1,"c2":m2,"c3":m3,"c4":m4}}
    return H

def evidencia_cortes(repo, cfg_path, focus_sel, run_dir, outdir):
    """Evidencia A3 sobre el repositorio real: verificación tag/SHA, inventarios por tipo,
       exclusiones con motivo (desde la salida publicada) y el caso F020 ByteSupplier."""
    os.makedirs(outdir, exist_ok=True)
    cfg=json.load(open(cfg_path,encoding="utf-8")); focus=[l.strip() for l in open(focus_sel,encoding="utf-8") if l.strip()]
    rows=[]
    for name,spec in cfg["cortes"].items():
        sha=resolve_cut(repo, spec.get("tag") or spec.get("sha"), spec.get("sha"))
        uni=universe(repo,sha); t=[path_type(p) for p in uni]
        eleg=sum(1 for p in focus if path_in_tree(repo,sha,p))
        rows.append([name,spec.get("tag",""),spec.get("sha",""),sha,"SI" if sha==spec.get("sha") else "NO",
                     _cut_instant(repo,sha),len(uni),t.count("produccion"),t.count("prueba"),t.count("otro"),
                     f"{eleg}/{len(focus)}"])
    write_csv(os.path.join(outdir,"cortes_verificacion.csv"),
              ["corte","tag","sha_configurado","sha_resuelto","coincide","decision_time","java_en_arbol",
               "produccion","pruebas","otros","rutas_piloto_en_arbol"], rows)
    import csv as _csv
    ds=list(_csv.DictReader(open(os.path.join(run_dir,"E2_DATASET_CONTRATO.csv"),encoding="utf-8")))
    exc=[[r["project_id"],[k for k,v in cfg["cortes"].items() if v.get("sha")==r["decision_sha"]][0],
          r["decision_sha"],r["path_at_decision"],r["motivo"],r["change_type"]] for r in ds if r["eligibility_status"]!="elegible"]
    write_csv(os.path.join(outdir,"exclusiones.csv"),["project_id","corte","decision_sha","ruta","motivo","detalle"],exc)
    # F020 ByteSupplier: alta, ancestría y árbol en cada corte
    p20="src/main/java/org/apache/commons/lang3/function/ByteSupplier.java"
    f=[]
    if p20 in focus:
        alta=git(repo,"log","--diff-filter=A","--format=%H|%cI",*[resolve_cut(repo,v.get("tag") or v.get("sha"),v.get("sha")) for v in cfg["cortes"].values()][-1:],"--",p20).split()
        alta_sha,alta_iso=alta[-1].split("|"); alta_iso=iso_norm(alta_iso)
        for name,spec in cfg["cortes"].items():
            sha=spec["sha"]; anc=git_raw(repo,"merge-base","--is-ancestor",alta_sha,sha).returncode
            a=analyze(repo,sha,p20)
            f.append([name,sha,alta_sha,alta_iso,{0:"si",1:"no"}.get(anc,f"error rc={anc}"),
                      "SI" if path_in_tree(repo,sha,p20) else "NO",a["eligibility_status"],a["motivo"],
                      a["prior_commits"],a["days_since_last_change"],";".join(x[:10] for x in a["commit_shas"])])
        write_csv(os.path.join(outdir,"F020_ByteSupplier.csv"),
                  ["corte","decision_sha","commit_alta","instante_alta","alta_es_ancestro_del_corte",
                   "en_arbol_del_corte","eligibility_status","motivo","prior_commits","days_since_last_change","shas"],f)
    print(f"evidencia A3 -> {outdir} (cortes={len(rows)}, exclusiones={len(exc)}, F020={len(f)} filas)")
    return 0


# ---------- A4: evidencia de procedencia (anexo Sprint 3A, sección 5) ----------
def evidencia_metricas(repo, cfg_path, focus_sel, run_dir, sprint2_dir, outdir):
    import csv as _csv
    from collections import defaultdict
    os.makedirs(os.path.join(outdir,"a4"), exist_ok=True)
    cfg=json.load(open(cfg_path,encoding="utf-8")); cortes=cfg["cortes"]
    focus=[l.strip() for l in open(focus_sel,encoding="utf-8") if l.strip()]
    rd=lambda f: list(_csv.DictReader(open(f,encoding="utf-8")))
    ds=rd(os.path.join(run_dir,"E2_DATASET_CONTRATO.csv")); ev=rd(os.path.join(run_dir,"E2_EVENTOS.csv"))
    D={(r["decision_sha"],r["path_at_decision"]):r for r in ds}
    E=defaultdict(list)
    for e in ev: E[(e["decision_sha"],e["path_at_decision"])].append(e)
    sha_of={k:v["sha"] for k,v in cortes.items()}
    s2=lambda f: os.path.join(sprint2_dir,f)
    aid={r["path"]:r["artifact_id"] for r in rd(s2("D3_ADJUDICACION_LINAJE_30.csv"))}
    # 1) comparación de métricas contra el Sprint 2 corregido
    previos={"T3":("D3_FOLD_TRAIN_CORREGIDO.csv",["prior_commits","churn","days_since_last_change","distinct_contributors"]),
             "T4":("D3_FOLD_TEST_CORREGIDO.csv",["prior_commits","churn","days_since_last_change","distinct_contributors"]),
             "T5":("D3_EVOLUTION_DATASET_CORREGIDO_commons-lang.csv",METRICAS)}
    comp=[]
    for corte,(fname,mets) in previos.items():
        prev={r["path"]:r for r in rd(s2(fname))}; sha=sha_of[corte]
        for p in focus:
            r=D[(sha,p)]; pv=prev.get(p)
            excl=[e for e in E[(sha,p)] if e["decision"]=="excluido" and e["motivo"].startswith("anterior al alta")]
            for m in mets:
                nuevo=r[m]
                if pv is None:
                    comp.append([corte,aid.get(p,""),p,m,"",nuevo,"",f"sin valor previo: la ruta no está en {fname} "
                                 f"(en este corte: {r['eligibility_status']}{', '+r['motivo'] if r['motivo'] else ''})",r["provenance_ref"]]); continue
                if nuevo=="" :
                    comp.append([corte,aid.get(p,""),p,m,pv[m],"","",f"sin valor nuevo ({r['motivo']})",r["provenance_ref"]]); continue
                dif=int(nuevo)-int(pv[m])
                if dif==0: expl="sin cambio"
                else:
                    if m=="prior_commits": esperado=-len(excl)
                    elif m=="lines_added": esperado=-sum(int(e["lines_added"]) for e in excl)
                    elif m=="lines_deleted": esperado=-sum(int(e["lines_deleted"]) for e in excl)
                    elif m=="churn": esperado=-sum(int(e["lines_added"])+int(e["lines_deleted"]) for e in excl)
                    else: esperado=None
                    lista=", ".join(f"{e['event_sha'][:10]} ({e['committer_instant'][:10]}, +{e['lines_added']}/-{e['lines_deleted']})" for e in excl)
                    expl=(f"se excluyen {len(excl)} eventos de la vida previa de la ruta: {lista}; "
                          f"el episodio vivo empieza en su re-alta (separacion por episodios)") if esperado==dif else \
                         "DIFERENCIA NO EXPLICADA: revisar"
                comp.append([corte,aid.get(p,""),p,m,pv[m],nuevo,dif,expl,r["provenance_ref"]])
    write_csv(os.path.join(outdir,"a4","comparacion_metricas.csv"),
              ["corte","artifact_id_sprint2","ruta","metrica","valor_previo","valor_nuevo","diferencia","explicacion","evidencia"],comp)
    # 2) linajes: git log --follow -M50% vs -M90% en T5 (umbral de similitud)
    T5=sha_of["T5"]; adj={r["path"]:r for r in rd(s2("D3_ADJUDICACION_LINAJE_30.csv"))}; lin=[]
    for p in focus:
        s50={e["sha"] for e in follow_events(repo,T5,p,"50%")}; s90={e["sha"] for e in follow_events(repo,T5,p,"90%")}
        raw=git(repo,"log","--follow","-M50%","--name-status","--format=@@%H|%cs",T5,"--",p); cur=None; trans=[]
        for ln in raw.splitlines():
            if ln.startswith("@@"): cur=ln[2:].split("|")
            elif ln[:1] in ("R","C") and cur:      # renombre (R) o COPIA (C) que --follow toma como continuidad
                q=ln.split("\t"); sim=int(q[0][1:] or 0)
                if sim<90:
                    tipo="copia" if ln[0]=="C" else "renombre"
                    trans.append(f"{cur[0][:10]} {cur[1]} {q[0]} ({tipo} al {sim} %, bajo el umbral de 90 %) {q[1]} -> {q[2]}")
        a=adj.get(p,{}); r=D[(T5,p)]
        lin.append([aid.get(p,""),p,len(s50),len(s90),len(s50&s90),len(s50-s90),len(s90-s50),
                    ";".join(sorted(x[:10] for x in s50-s90)),";".join(sorted(x[:10] for x in s90-s50)),
                    trans[0] if trans else "",a.get("commits_follow50",""),a.get("commits_follow90_corr",""),
                    "SI" if (str(len(s50)),str(len(s90)))==(a.get("commits_follow50"),a.get("commits_follow90_corr")) else "NO",
                    r["prior_commits"],r["identity_status"]])
    write_csv(os.path.join(outdir,"linajes.csv"),
              ["artifact_id_sprint2","ruta","commits_follow_M50","commits_follow_M90","compartidos","solo_M50","solo_M90",
               "shas_solo_M50","shas_solo_M90","transicion_donde_cambia_el_seguimiento_M50",
               "sprint2_follow50","sprint2_follow90_corr","coincide_con_sprint2","prior_commits_episodio_vivo","identity_status"],lin)
    # 3) F003 ClassUtils: eventos de identidad del Sprint 2 contrastados con Git y con el episodio vivo
    pc=[p for p in focus if p.endswith("/ClassUtils.java")]; f3=[]
    if pc:
        pc=pc[0]; evT5={e["event_sha"][:9]:e for e in E[(T5,pc)]}
        for r in rd(s2("D3_ARTIFACT_IDENTITY_CORREGIDO.csv")):
            if r["artifact_id"]!="F003": continue
            full=git(repo,"rev-parse",r["commit"]+"^{commit}").strip()
            ns=git(repo,"show","--name-status","-M90%","--format=",full)
            st=[l for l in ns.splitlines() if l.split("\t")[-1]==r["path"]]
            e=evT5.get(r["commit"][:9],{})
            f3.append([r["commit"],full,r["timestamp"],r["path"],r["change_type"],st[0].split("\t")[0] if st else "NO ENCONTRADO",
                       e.get("decision",""),e.get("tipo_cambio",""),e.get("lines_added",""),e.get("lines_deleted",""),
                       e.get("motivo","")])
        write_csv(os.path.join(outdir,"a4","F003_ClassUtils.csv"),
                  ["commit_sprint2","sha_completo","fecha","ruta","tipo_sprint2","estado_en_git_M90",
                   "decision_en_T5","tipo_en_T5","lines_added","lines_deleted","motivo"],f3)
    # 4) colaboradores: regla vigente = nombre de autor; efecto de usar el correo (sin publicar correos)
    al=[]
    for corte,sha in sha_of.items():
        for p in focus:
            r=D[(sha,p)]
            if r["eligibility_status"]!="elegible": continue
            shas=[e["event_sha"] for e in E[(sha,p)] if e["decision"]=="incluido"]
            out=git(repo,"show","-s","--format=%an|%ae",*shas) if shas else ""
            pares={tuple(l.split("|",1)) for l in out.splitlines() if "|" in l}
            por_nombre=defaultdict(set); por_correo=defaultdict(set)
            for n,c in pares: por_nombre[n].add(c.lower()); por_correo[c.lower()].add(n)
            n_nom=len(por_nombre); n_cor=len(por_correo)
            if n_nom!=n_cor:
                varios=[f"{n} ({len(c)} correos)" for n,c in sorted(por_nombre.items()) if len(c)>1]
                comp_=[" / ".join(sorted(n)) for c,n in sorted(por_correo.items()) if len(n)>1]
                al.append([corte,p,r["distinct_contributors"],n_nom,n_cor,"; ".join(varios),"; ".join(comp_)])
    write_csv(os.path.join(outdir,"a4","colaboradores_alias.csv"),
              ["corte","ruta","distinct_contributors_publicado","por_nombre","por_correo",
               "nombres_con_varios_correos","nombres_distintos_con_el_mismo_correo"],al)
    # 5) ejemplo controlado: dos conjuntos del MISMO tamaño y elementos diferentes
    fx=os.path.join(tempfile.mkdtemp(prefix="fix_"),"repo"); build_fixture_py(fx)
    t1=resolve_cut(fx,"cut-T1"); t2=resolve_cut(fx,"cut-T2")
    b=analyze(fx,t1,"Beta.java"); d=analyze(fx,t2,"Delta.java")
    sb,sd=set(b["commit_shas"]),set(d["commit_shas"])
    write_csv(os.path.join(outdir,"a4","ejemplo_mismo_tamano.csv"),
              ["observacion","prior_commits","shas","compartidos","conclusion"],
              [["Beta.java@cut-T1",b["prior_commits"],";".join(sorted(sb)),len(sb&sd),""],
               ["Delta.java@cut-T2",d["prior_commits"],";".join(sorted(sd)),len(sb&sd),
                "mismo conteo y ningun SHA compartido: comparar conteos no basta; se comparan conjuntos de SHA"]])
    noexp=[c for c in comp if c[7].startswith("DIFERENCIA NO EXPLICADA")]
    print(f"evidencia A4 -> {outdir}: comparacion={len(comp)} filas ({sum(1 for c in comp if c[6] not in ('',0))} con diferencia, "
          f"{len(noexp)} sin explicar); linajes={len(lin)} (difieren M50/M90: {sum(1 for l in lin if l[5] or l[6])}); "
          f"F003={len(f3)} eventos; alias={len(al)} observaciones")
    return 1 if noexp else 0


# ---------- A5: repetición e integridad (anexo Sprint 3A, sección 6) ----------
SECCIONES_COMPARABLES=["esquema_manifiesto","project_id","codigo","configuracion","seleccion","comando","reglas","cortes","salidas"]

def comparar(dir1, dir2, salida_csv=None):
    """Compara dos carpetas run/ de ejecuciones distintas. Los archivos de datos deben coincidir
       byte a byte; del manifiesto se comparan sólo las secciones de datos (no 'ejecucion')."""
    import csv as _csv
    from collections import Counter
    f1={f for f in os.listdir(dir1) if f!="RUN_MANIFEST.json"}; f2={f for f in os.listdir(dir2) if f!="RUN_MANIFEST.json"}
    filas=[]; ok=True
    for f in sorted(f1|f2):
        h1=sha256_full(os.path.join(dir1,f)) if f in f1 else "(falta)"
        h2=sha256_full(os.path.join(dir2,f)) if f in f2 else "(falta)"
        filas.append([f,h1,h2,"SI" if h1==h2 else "NO"]); ok&=(h1==h2)
    m1=json.load(open(os.path.join(dir1,"RUN_MANIFEST.json"),encoding="utf-8"))
    m2=json.load(open(os.path.join(dir2,"RUN_MANIFEST.json"),encoding="utf-8"))
    for k in SECCIONES_COMPARABLES:
        igual=m1.get(k)==m2.get(k); ok&=igual
        filas.append([f"RUN_MANIFEST.json#{k}","","","SI" if igual else "NO"])
    filas.append(["RUN_MANIFEST.json#ejecucion (informativo, no se compara)",
                  m1.get("ejecucion",{}).get("fecha_utc",""),m2.get("ejecucion",{}).get("fecha_utc",""),"n/a"])
    ds=list(_csv.DictReader(open(os.path.join(dir1,"E2_DATASET_CONTRATO.csv"),encoding="utf-8")))
    ev=list(_csv.DictReader(open(os.path.join(dir1,"E2_EVENTOS.csv"),encoding="utf-8")))
    resumen=(f"observaciones={len(ds)}; elegibles={sum(r['eligibility_status']=='elegible' for r in ds)}; "
             f"motivos={dict(Counter(r['motivo'] for r in ds if r['motivo']))}; "
             f"eventos incluidos={sum(e['decision']=='incluido' for e in ev)}, excluidos={sum(e['decision']=='excluido' for e in ev)}")
    if salida_csv:
        os.makedirs(os.path.dirname(os.path.abspath(salida_csv)),exist_ok=True)
        write_csv(salida_csv,["archivo_o_seccion","sha256_ejecucion_1","sha256_ejecucion_2","identico"],filas)
    for f in filas: print(f"  {'OK ' if f[3] in ('SI','n/a') else 'DIF'} {f[0]}")
    print(("COMPARACION: IDENTICAS - " if ok else "COMPARACION: DIFIEREN - ")+resumen)
    return 0 if ok else 1

def huellas(run_dir):
    """Verifica, en un clon, que cada salida declarada en RUN_MANIFEST.json tenga la misma huella
       SHA-256 en los bytes guardados en Git (HEAD) y en los bytes descargados; y que el manifiesto
       declare TODAS las tablas presentes (ninguna tabla antigua se entrega como actual)."""
    man=json.load(open(os.path.join(run_dir,"RUN_MANIFEST.json"),encoding="utf-8")); sal=man.get("salidas") or {}
    if not sal: print("El manifiesto no declara salidas"); return 1
    presentes={f for f in os.listdir(run_dir) if f!="RUN_MANIFEST.json"}
    fallos=0; en_repo=git_raw(run_dir,"rev-parse","--is-inside-work-tree").returncode==0
    for nombre,esperado in sorted(sal.items()):
        ruta=os.path.join(run_dir,nombre)
        local=os.path.isfile(ruta) and sha256_full(ruta)==esperado
        if en_repo:
            r=subprocess.run(["git","-C",run_dir,"show","HEAD:./"+nombre],capture_output=True)
            en_git=r.returncode==0 and hashlib.sha256(r.stdout).hexdigest()==esperado
        else: en_git=None
        print(f"  {nombre:34} Git {en_git}  clon {local}")
        fallos+=int(not local or en_git is False)
    sobran=sorted(presentes-set(sal)); faltan=sorted(set(sal)-presentes)
    if sobran: print(f"  tablas presentes NO declaradas en el manifiesto: {sobran}"); fallos+=len(sobran)
    if faltan: print(f"  tablas declaradas que no estan: {faltan}"); fallos+=len(faltan)
    print("HUELLAS: OK - todas las salidas coinciden en Git y en el clon; el manifiesto declara todas las tablas"
          if not fallos else f"HUELLAS: FALLA ({fallos})")
    return 1 if fallos else 0

# ---------- AUTOPRUEBA (positivas + negativas) sobre el fixture ----------
PRUEBAS_HDR=["caso","entrada_o_historia","comando","resultado_esperado","resultado_observado",
             "codigo_salida","estado","ubicacion_evidencia"]

def selftest(fixdir=None, registro=None):
    fixdir = fixdir or os.path.join(tempfile.mkdtemp(prefix="fix_"),"repo")
    build_fixture_py(fixdir)
    R=fixdir; cases=[]; detalle=[]
    me=os.path.abspath(__file__)
    ENT="fixture controlado (build_fixture_py: Alpha/Beta/Gamma/Delta; cortes cut-T1..cut-T3)"
    CMD="py scripts/sprint3_e2.py --selftest"
    PH={R:"<fixture>"}
    def _disp(x):
        x=str(x)
        for k,v in sorted(PH.items(), key=lambda kv:-len(kv[0])): x=x.replace(k,v).replace(k.replace("\\","/"),v)
        return x.replace("\\","/")          # mismo texto en Windows y Linux
    def chk(name, cond, esp=None, obs=None, entrada=ENT, comando=CMD, codigo="", ubic=None):
        cases.append({"caso":name,"ok":bool(cond),"entrada_o_historia":entrada,"comando":_disp(comando),
                      "resultado_esperado":_disp(esp if esp is not None else name),
                      "resultado_observado":_disp(obs if obs is not None else ("se cumple" if cond else "NO se cumple")),
                      "codigo_salida":codigo,"ubicacion_evidencia":ubic or f"scripts/sprint3_e2.py: selftest(), caso '{name}'"})
    def run_cli(args, env_extra=None):
        env=dict(os.environ); env["PYTHONIOENCODING"]="utf-8"
        if env_extra: env.update(env_extra)
        r=subprocess.run([sys.executable,me,*args],capture_output=True,env=env)
        return r.returncode,(r.stderr+r.stdout).decode("utf-8","replace")
    def _primera(msg): return (msg.strip().splitlines() or [""])[0][:180]
    def _huellas_dir(d):
        return {f:sha256_full(os.path.join(d,f)) for f in sorted(os.listdir(d))} if os.path.isdir(d) else None
    def neg(name, args, codigo, fragmento, estado_ok, estado_desc, entrada=ENT, env_extra=None):
        """Prueba NEGATIVA: el rechazo cuenta como correcto sólo si coincide el código de salida,
           el mensaje explica la causa y el estado final de los archivos es el previsto."""
        c,msg=run_cli(args, env_extra); est=bool(estado_ok())
        linea=next((l.strip()[:180] for l in msg.splitlines() if fragmento in l), _primera(msg))
        chk(name, c==codigo and fragmento in msg and est,
            esp=f"rechazo con codigo {codigo}; mensaje con '{fragmento}'; {estado_desc}",
            obs=f"codigo {c}; mensaje: {linea}; estado de archivos: {'el previsto' if est else 'NO el previsto'}",
            entrada=entrada, comando="py scripts/sprint3_e2.py "+" ".join(args), codigo=c)
    T1=resolve_cut(R,"cut-T1"); T2=resolve_cut(R,"cut-T2"); T3=resolve_cut(R,"cut-T3")
    # A3 universo as-of
    chk("universo T1 = {Alpha,Beta}", universe(R,T1)==["Alpha.java","Beta.java"])
    chk("universo T2 = {Delta,Gamma}", universe(R,T2)==["Delta.java","Gamma.java"])
    # A3 elegibilidad negativa
    chk("Delta NO elegible en T1 (no nacido)", analyze(R,T1,"Delta.java")["motivo"]=="no_nacido")
    chk("Beta NO elegible en T2 (eliminado)", analyze(R,T2,"Beta.java")["motivo"]=="eliminado")
    # A2 identidad / episodios
    g2=analyze(R,T2,"Gamma.java"); g3=analyze(R,T3,"Gamma.java")
    chk("Gamma identidad por renombre (desde Alpha)", g2["identity_status"]=="sustentada_renombre")
    chk("Gamma prior_commits T2 = 2", g2["prior_commits"]==2)
    chk("Gamma prior_commits T3 = 3", g3["prior_commits"]==3)
    b3=analyze(R,T3,"Beta.java")
    chk("Beta@T3 es reintroduccion", b3["identity_status"]=="indeterminado_reintroduccion")
    chk("Beta@T3 prior_commits = 1 (NO hereda la Beta vieja)", b3["prior_commits"]==1)
    chk("Beta@T3 episodio = ep2", b3["episode_id"]=="Beta.java#ep2")
    # A1 negativas (fail-closed): código, mensaje y estado de archivos
    def rc(args): return run_cli(args)[0]
    _solo_lectura=lambda: True
    neg("repo inexistente aborta", ["universe","/no/existe","cut-T1"], 2, "la ruta del repositorio no existe",
        _solo_lectura, "consulta de solo lectura: no escribe archivos")
    neg("tag/SHA inexistente aborta", ["universe",R,"cut-NADA"], 2, "(tag/SHA no existe)",
        _solo_lectura, "consulta de solo lectura: no escribe archivos")
    neg("discrepancia tag/SHA aborta", ["universe",R,"cut-T1","--sha","0"*40], 2, "discrepancia tag/SHA",
        _solo_lectura, "consulta de solo lectura: no escribe archivos")
    # A1 lectura de Git vs ausencia: una ruta ausente es False; un error de lectura ABORTA
    chk("ruta ausente en el arbol = False (no error)", path_in_tree(R,T1,"NoExiste.java")==False)
    def _exits(fn):
        """(se detuvo?, mensaje) de una llamada en el mismo proceso."""
        import io, contextlib
        buf=io.StringIO()
        try:
            with contextlib.redirect_stderr(buf): fn()
            return False, buf.getvalue()
        except SystemExit: return True, buf.getvalue()
    _e,_m=_exits(lambda: path_in_tree(R,"deadbeef"*5,"Alpha.java"))
    chk("error de lectura de Git se detiene (no es no_nacido)", _e and "error de lectura de Git" in _m and "ERROR[2]" in _m,
        esp="se detiene con ERROR[2] 'error de lectura de Git' (no devuelve 'ausente' ni 'no_nacido')",
        obs=f"se detuvo={_e}; mensaje: {_primera(_m)}", codigo=2 if _e else 0)
    # A1 run(): insumos incompletos y rutas duplicadas se rechazan antes de publicar
    a1=tempfile.mkdtemp(prefix="a1_")
    def _wr(name, text):
        p=os.path.join(a1,name)
        with open(p,"w",newline="\n") as f: f.write(text)
        return p
    cj=_wr("cortes.json", json.dumps({"project_id":"fixture","cortes":{"T1":{"sha":T1}}}))
    cj_vacio=_wr("vacio.json", json.dumps({"project_id":"fixture","cortes":{}}))
    cj_sin_pid=_wr("sin_pid.json", json.dumps({"T1":{"sha":T1}}))
    fsel=_wr("focus.txt","Beta.java\n")
    sel_vacia=_wr("sel_vacia.txt","\n  \n")
    sel_dup=_wr("sel_dup.txt","Beta.java\nBeta.java\n")
    PH[a1]="<tmp>"
    def _sin_salida(o): return lambda: not os.path.exists(os.path.join(o,"run"))
    _ns="no se publica ninguna carpeta run/"
    o_=os.path.join(a1,"neg_pid"); neg("configuracion sin project_id se rechaza", ["run",R,cj_sin_pid,fsel,o_], 2, "se requiere", _sin_salida(o_), _ns)
    o_=os.path.join(a1,"neg_vacio"); neg("plan de cortes vacio se rechaza", ["run",R,cj_vacio,fsel,o_], 2, "plan de cortes", _sin_salida(o_), _ns)
    o_=os.path.join(a1,"neg_sel"); neg("seleccion vacia se rechaza", ["run",R,cj,sel_vacia,o_], 2, "no hay rutas que analizar", _sin_salida(o_), _ns)
    o_=os.path.join(a1,"neg_dup"); neg("ruta duplicada en la seleccion se rechaza", ["run",R,cj,sel_dup,o_], 2, "rutas duplicadas", _sin_salida(o_), _ns)
    # A1 promocion atomica: una ejecucion fallida NO destruye la salida valida previa
    out=os.path.join(a1,"out")
    _c,_msg=run_cli(["run",R,cj,fsel,out])
    chk("ejecucion valida publica run/", _c==0 and os.path.isdir(os.path.join(out,"run")),
        esp="codigo 0 y carpeta run/ publicada", obs=f"codigo {_c}; run/ existe={os.path.isdir(os.path.join(out,'run'))}",
        comando="py scripts/sprint3_e2.py run <fixture> <tmp>/cortes.json <tmp>/focus.txt <tmp>/out", codigo=_c)
    _antes=_huellas_dir(os.path.join(out,"run"))
    _intacta=lambda: _huellas_dir(os.path.join(out,"run"))==_antes and not os.path.isdir(os.path.join(out,"run.new")) \
                     and not os.path.isdir(os.path.join(out,"run.bak"))
    neg("fallo posterior conserva intacta la salida valida previa", ["run",R,cj,sel_dup,out], 2, "rutas duplicadas",
        _intacta, "run/ previa identica (mismas huellas de todos sus archivos); sin run.new ni run.bak")
    neg("A1 falla simulada JUSTO al activar: se conserva la salida valida previa", ["run",R,cj,fsel,out], 3,
        "fallo al activar la nueva salida", _intacta,
        "run/ previa identica (mismas huellas); la salida nueva a medias se elimina; sin run.new ni run.bak",
        env_extra={"SPRINT3_SIMULAR_FALLA_ACTIVACION":"1"})
    neg("A4 run() no publica si las metricas no se reconstruyen desde los eventos", ["run",R,cj,fsel,out], 3,
        "A4 fallida (no se publica)", _intacta,
        "run/ previa identica (mismas huellas); la salida con eventos alterados no se publica",
        env_extra={"SPRINT3_SIMULAR_EVENTOS_ALTERADOS":"1"})
    # A2 historias controladas (resultados esperados definidos a mano)
    H=build_a2_histories(os.path.join(tempfile.mkdtemp(prefix="hist_"),"h"))
    rows=eval_a2(H)
    for caso in H:
        rc_=[r for r in rows if r["caso"]==caso]
        chk(f"A2 {caso}: {sum(r['estado']=='cumple' for r in rc_)}/{len(rc_)} consultas como se esperaba",
            all(r["estado"]=="cumple" for r in rc_))
    ra=a2_rows_by(rows,"reutilizacion_rutas","T","A.java"); rd=a2_rows_by(rows,"reutilizacion_rutas","T","D.java")
    chk("A2 reutilizacion: A y D vivos con claves distintas", (ra["artifact_id"],ra["episode_id"])!=(rd["artifact_id"],rd["episode_id"]))
    _e,_m=_exits(lambda: check_keys([["p","A.java","A.java#ep1","A.java","s"+"0"*39,"","elegible"],
                                      ["p","A.java","A.java#ep1","D.java","s"+"0"*39,"","elegible"]]))
    chk("A2 conflicto de claves bloquea la publicacion", _e and "conflicto de claves" in _m and "ERROR[3]" in _m,
        esp="se detiene con ERROR[3] 'conflicto de claves' mostrando las dos rutas en conflicto",
        obs=f"se detuvo={_e}; mensaje: {_primera(_m)}", codigo=3 if _e else 0,
        entrada="dos filas elegibles (A.java y D.java) con la misma clave")
    for r_ in rows:
        detalle.append({"caso":f"A2 consulta {r_['caso']} {r_['corte']} {r_['ruta']}","ok":r_["estado"]=="cumple",
                        "entrada_o_historia":f"historia controlada '{r_['caso']}' (build_a2_histories)",
                        "comando":"py scripts/sprint3_e2.py casos evidencia_e2/a2","resultado_esperado":r_["esperado"],
                        "resultado_observado":f"artifact={r_['artifact_id']}; episodio={r_['episode_id']}; "
                                              f"identidad={r_['identity_status'] or '-'}; motivo={r_['motivo'] or '-'}; "
                                              f"prior_commits={r_['prior_commits']}; shas={r_['shas_incluidos'] or '-'}",
                        "codigo_salida":"","ubicacion_evidencia":f"evidencia_e2/a2/casos_identidad.csv (caso={r_['caso']}, corte={r_['corte']}, ruta={r_['ruta']})"})
    hr=H["reutilizacion_rutas"]; cfgr=_wr("reuso.json", json.dumps({"project_id":"fixture","cortes":{"T":{"sha":hr["cortes"]["T"]}}}))
    s_ad=_wr("ad.txt","A.java\nD.java\n"); s_da=_wr("da.txt","D.java\nA.java\n")
    otro=os.path.join(tempfile.mkdtemp(prefix="otra_carpeta_"),"clon_movido")
    subprocess.run(["git","clone","-q",hr["repo"],otro],check=True)
    o1,o2=os.path.join(a1,"est1"),os.path.join(a1,"est2")
    rc(["run",hr["repo"],cfgr,s_ad,o1]); rc(["run",otro,cfgr,s_da,o2])
    def _reg(o): return sorted(open(os.path.join(o,"run","E2_REGISTRO_IDENTIDAD.csv"),encoding="utf-8").read().splitlines())
    chk("A2 estabilidad: mismas claves con orden invertido y en otra carpeta",
        os.path.isdir(os.path.join(o1,"run")) and _reg(o1)==_reg(o2))
    # A3 instantes: 'Z' (Git reciente) y '+00:00' (Git anterior) son el mismo instante y el mismo texto
    chk("A3 instante UTC 'Z' se normaliza a '+00:00' (independiente de la version de Git)",
        iso_norm("2021-09-02T03:00:00Z")=="2021-09-02T03:00:00+00:00"
        and _inst("2021-09-02T03:00:00Z")==_inst("2021-09-02T03:00:00+00:00")
        and iso_norm("2021-06-05T12:00:00-06:00")=="2021-06-05T12:00:00-06:00")
    # A3 cortes y temporalidad (resultados esperados definidos a mano)
    H3=build_a3_histories(os.path.join(tempfile.mkdtemp(prefix="hist3_"),"h"))
    h=H3["fecha_discordante"]; fa=analyze(h["repo"],h["cortes"]["T"],"A.java"); fb=analyze(h["repo"],h["cortes"]["T"],"B.java")
    chk("A3 fecha discordante: A aislada (no elegible, motivo fecha_discordante)",
        fa["eligibility_status"]=="no_elegible" and fa["motivo"]=="fecha_discordante")
    chk("A3 fecha discordante: muestra ambos SHA e instantes",
        h["shas"]["c1"][:12] in fa["change_type"] and h["shas"]["c2"][:12] in fa["change_type"]
        and "2021-06-05T12:00:00-06:00" in fa["change_type"] and "2021-06-03T12:00:00-06:00" in fa["change_type"])
    chk("A3 fecha discordante: sin recencia inventada (ni -2 ni 0)", fa["days_since_last_change"]=="")
    chk("A3 fecha discordante: B del mismo corte sigue elegible", fb["eligibility_status"]=="elegible" and fb["prior_commits"]==1)
    cfgd=_wr("disc.json", json.dumps({"project_id":"fixture","cortes":{"T":{"sha":h["cortes"]["T"]}}}))
    od=os.path.join(a1,"disc"); rc(["run",h["repo"],cfgd,_wr("ab.txt","A.java\nB.java\n"),od])
    _reg=open(os.path.join(od,"run","E2_REGISTRO_IDENTIDAD.csv"),encoding="utf-8").read()
    chk("A3 fecha discordante: A excluida del conjunto utilizable (registro)", "B.java" in _reg and ",A.java," not in _reg)
    h=H3["rama_lateral"]; la=analyze(h["repo"],h["cortes"]["T"],"A.java")
    chk("A3 rama lateral no fusionada no aporta eventos",
        la["commit_shas"]==[h["shas"]["c1"]] and h["shas"]["c2"] not in la["commit_shas"] and la["days_since_last_change"]==2)
    h=H3["fusion"]; fu=analyze(h["repo"],h["cortes"]["T"],"A.java")
    _ex={e["sha"]:e["motivo"] for e in fu["eventos_excluidos"]}
    chk("A4 fusion: el cambio lateral cuenta una vez y el commit de fusion se excluye con motivo",
        fu["commit_shas"]==sorted([h["shas"]["c1"],h["shas"]["c2"]]) and fu["prior_commits"]==2
        and _ex.get(h["shas"]["c4"],"").startswith("fusion"),
        esp="incluidos {c1,c2}; prior_commits=2; c4 (fusion) excluido con motivo 'fusion'",
        obs=f"incluidos={[x[:10] for x in fu['commit_shas']]}; prior_commits={fu['prior_commits']}; "
            f"c4 excluido con motivo: {_ex.get(h['shas']['c4'],'(no excluido)')[:60]}",
        entrada="historia: alta de A; cambio de A en rama lateral; cambio de B en principal; fusion --no-ff (corte)")
    h=H3["recencia_utc"]; ru=analyze(h["repo"],h["cortes"]["T"],"A.java")
    chk("A3 recencia en UTC: 20:00 -06:00 (dia 1) vs 03:00 UTC (dia 2) = 0 dias, elegible",
        ru["eligibility_status"]=="elegible" and ru["days_since_last_change"]==0)
    h=H3["reejecucion_asof"]; cfgs=_wr("asof.json", json.dumps({"project_id":"fixture","cortes":{"T":{"sha":h["cortes"]["T"]}}}))
    sel=_wr("asof.txt","src/main/java/A.java\nsrc/main/java/B.java\n")
    oa,ob=os.path.join(a1,"asof1"),os.path.join(a1,"asof2")
    rc(["run",h["repo"],cfgs,sel,oa])
    h["rm"]("src/main/java/A.java"); h["w"]("src/main/java/B.java","class B {}\n"); h["c"]("c2: elimina A y crea B","2021-08-02")
    rc(["run",h["repo"],cfgs,sel,ob])
    def _rd(o,f): return open(os.path.join(o,"run",f),encoding="utf-8").read()
    chk("A3 re-ejecucion as-of: mismo corte da los mismos datos tras borrar A y crear B",
        all(_rd(oa,f)==_rd(ob,f) for f in ("E2_DATASET_CONTRATO.csv","E2_REGISTRO_IDENTIDAD.csv","E2_UNIVERSO_T.csv"))
        and "src/main/java/A.java" in _rd(ob,"E2_REGISTRO_IDENTIDAD.csv") and "B.java" not in _rd(ob,"E2_REGISTRO_IDENTIDAD.csv"))
    chk("A3 universo clasificado: 1 produccion y 1 prueba",
        [l.split(",")[3] for l in _rd(oa,"E2_UNIVERSO_T.csv").splitlines()[1:]]==["produccion","prueba"])
    det=os.path.join(tempfile.mkdtemp(prefix="detached_"),"clon")
    subprocess.run(["git","clone","-q",R,det],check=True); subprocess.run(["git","-C",det,"checkout","-q","--detach",T3],check=True)
    _k=lambda a:{k:a[k] for k in ("artifact_id","episode_id","identity_status","prior_commits","lines_added",
                                  "lines_deleted","churn","days_since_last_change","distinct_contributors","commit_shas")}
    chk("A3 HEAD separado con SHA exacto = mismo calculo que el tag",
        all(_k(analyze(det,T3,p))==_k(analyze(R,resolve_cut(R,"cut-T3"),p)) for p in ("Gamma.java","Beta.java","Delta.java")))
    # A4 procedencia: cada métrica se reconstruye desde E2_EVENTOS.csv; una alteración se detecta
    cfg3=_wr("t123.json", json.dumps({"project_id":"fixture","cortes":{"T1":{"sha":T1},"T2":{"sha":T2},"T3":{"sha":T3}}}))
    o4=os.path.join(a1,"a4"); rc(["run",R,cfg3,_wr("abgd.txt","Alpha.java\nBeta.java\nGamma.java\nDelta.java\n"),o4])
    r4=os.path.join(o4,"run")
    chk("A4 verificar: metricas reconstruidas desde eventos y claves cruzadas", rc(["verificar",r4])==0)
    import csv as _csv
    ds4=list(_csv.DictReader(open(os.path.join(r4,"E2_DATASET_CONTRATO.csv"),encoding="utf-8")))
    b3=[r for r in ds4 if r["path_at_decision"]=="Beta.java" and r["decision_sha"]==T3][0]
    d1=[r for r in ds4 if r["path_at_decision"]=="Delta.java" and r["decision_sha"]==T1][0]
    chk("A4 evidence_status: observado si hay eventos; no_aplicable si la ruta no esta en el arbol",
        set(v.split("=")[1] for v in b3["evidence_status"].split(";"))=={"observado"}
        and set(v.split("=")[1] for v in d1["evidence_status"].split(";"))=={"no_aplicable"})
    chk("A4 provenance_ref localiza los eventos de la fila",
        b3["provenance_ref"]==f"E2_EVENTOS.csv#fixture|Beta.java|Beta.java#ep2|{T3}" and d1["provenance_ref"].startswith("E2_UNIVERSO_T1.csv"))
    ev4=list(_csv.DictReader(open(os.path.join(r4,"E2_EVENTOS.csv"),encoding="utf-8")))
    _inc=[e for e in ev4 if e["decision_sha"]==T3 and e["path_at_decision"]=="Beta.java" and e["decision"]=="incluido"]
    _exc=[e for e in ev4 if e["decision_sha"]==T3 and e["path_at_decision"]=="Beta.java" and e["decision"]=="excluido"]
    chk("A4 eventos: Beta@T3 incluye solo su re-alta; la vida previa queda excluida con motivo",
        [e["event_sha"] for e in _inc]==[T3] and _inc[0]["tipo_cambio"]=="alta"
        and len(_exc)>=1 and all(e["motivo"].startswith("anterior al alta del episodio vivo") for e in _exc))
    def _tamper(fname, fn):
        t=os.path.join(a1,"tamper_"+fname); shutil.rmtree(t, ignore_errors=True); shutil.copytree(r4,t)
        rows=open(os.path.join(t,fname),encoding="utf-8").read().splitlines(); rows=fn(rows)
        with open(os.path.join(t,fname),"w",encoding="utf-8",newline="\n") as f: f.write("\n".join(rows)+"\n")
        return rc(["verificar",t])
    def _sube_lineas(rows):
        h=rows[0].split(","); i=h.index("lines_added"); j=h.index("decision")
        for n,l in enumerate(rows[1:],1):
            c=l.split(",")
            if c[j]=="incluido": c[i]=str(int(c[i])+1); rows[n]=",".join(c); break
        return rows
    def _neg_tamper(name, fname, fn, fragmento):
        t=os.path.join(a1,"tamper_"+fname); _tamper(fname, fn); antes=_huellas_dir(t)
        neg(name, ["verificar",t], 1, fragmento, lambda: _huellas_dir(t)==antes,
            "verificar es de solo lectura: los archivos quedan iguales",
            entrada=f"copia de run/ del fixture con {fname} alterado")
    _neg_tamper("A4 verificar detecta un evento alterado (+1 linea)","E2_EVENTOS.csv",_sube_lineas,"lines_added: dataset=")
    _neg_tamper("A4 verificar detecta una fila borrada del registro de identidad","E2_REGISTRO_IDENTIDAD.csv",
                lambda r:r[:-1],"en dataset y no en registro")
    # A5 autor con nombre fuera de cp1252 (p. ej. 'Đ' = bytes C4 90): se lee igual en Windows y Linux
    du=os.path.join(tempfile.mkdtemp(prefix="utf8_"),"repo"); _g,_w,_rm,_c=_mkrepo(du)
    _g("config","user.name","\u0110or\u0111e \u5f90\u68a6\u65d7"); _w("A.java","class A {}\n"); u_=_c("alta de A","2021-12-01")
    au=analyze(du,u_,"A.java")
    chk("A5 autor con nombre no ASCII (UTF-8, fuera de cp1252) se lee igual en cualquier sistema",
        au["eligibility_status"]=="elegible" and au["distinct_contributors"]==1
        and au["eventos"][0]["autor"]=="\u0110or\u0111e \u5f90\u68a6\u65d7",
        esp="autor leido como 'Đorđe 徐梦旗'; 1 colaborador; sin error de decodificacion",
        obs=f"autor leido: {au['eventos'][0]['autor'] if au.get('eventos') else '(sin eventos)'}; colaboradores={au['distinct_contributors']}",
        entrada="historia: un commit cuyo autor tiene letras fuera de cp1252 (como en commons-lang)")
    # A5 expectativa manual: valores fijados ANTES de ejecutar el programa (anexo, sección 6)
    ESPERADO={"prior_commits":2,"lines_added":2,"lines_deleted":1,"churn":3,"days_since_last_change":0,"distinct_contributors":1}
    dm=os.path.join(tempfile.mkdtemp(prefix="manual_"),"repo"); _g,_w,_rm,_c=_mkrepo(dm)
    _w("A.java","linea original\n"); _c("dia 1: el autor crea A.java con una linea","2021-10-01")
    _w("A.java","linea sustituida\n"); m2=_c("dia 2: el mismo autor sustituye esa linea","2021-10-02")
    am=analyze(dm,m2,"A.java"); obsm={k:am[k] for k in ESPERADO}
    chk("A5 expectativa manual: A.java creada el dia 1 y su linea sustituida el dia 2 (corte en el 2o commit)",
        obsm==ESPERADO, esp=json.dumps(ESPERADO), obs=json.dumps(obsm),
        entrada="historia manual: un mismo autor crea A.java con 1 linea (dia 1) y la sustituye por otra (dia 2); corte = 2o commit")
    # A5 reproducibilidad / robustez
    r1=analyze(R,T3,"Gamma.java"); r2=analyze(R,T3,"Gamma.java")
    chk("dos corridas identicas (determinismo)", r1==r2)
    chk("artifact_id estable = raiz de identidad (Gamma -> Alpha)", g3["artifact_id"]=="Alpha.java")
    bt1=analyze(R,T1,"Beta.java"); dt2=analyze(R,T2,"Delta.java")
    chk("igual nº de commits (1) con distinto conjunto de SHAs",
        bt1["prior_commits"]==1 and dt2["prior_commits"]==1 and set(bt1["commit_shas"])!=set(dt2["commit_shas"]))
    c2sha=subprocess.run(["git","-C",R,"rev-list","-n1","cut-T2"],capture_output=True,encoding="utf-8",errors="replace").stdout.strip()
    chk("detached HEAD / SHA crudo aceptado", universe(R,c2sha)==["Delta.java","Gamma.java"])
    chk("universo de T1 invariante ante commits posteriores", universe(R,T1)==["Alpha.java","Beta.java"])
    ok=all(c["ok"] for c in cases)
    print("=== AUTOPRUEBA sprint3_e2.py (fixture controlado) ===")
    for c in cases: print(f"  [{'PASS' if c['ok'] else 'FALLA'}] {c['caso']}")
    if registro:   # se escribe SIEMPRE (también si hay fallos: los fallos se informan)
        write_csv(registro, PRUEBAS_HDR, [[c["caso"],c["entrada_o_historia"],c["comando"],c["resultado_esperado"],
                  c["resultado_observado"],c["codigo_salida"],"cumple" if c["ok"] else "falla",c["ubicacion_evidencia"]]
                  for c in cases+detalle])
        print(f"registro de pruebas -> {registro} ({len(cases)} pruebas + {len(detalle)} consultas A2)")
    if not ok: sys.exit(4)
    print(f"AUTOPRUEBA: {len(cases)}/{len(cases)} PASS (positivas y negativas).")
    return 0

if __name__=="__main__":
    a=sys.argv[1:]
    def opt(flag):
        return a[a.index(flag)+1] if flag in a else None
    if not a: die("ver encabezado para uso",2)
    if a[0]=="--selftest":     # --selftest [carpeta_fixture] [--registro evidencia_e2/pruebas.csv]
        reg=opt("--registro"); resto=[x for x in a[1:] if x not in ("--registro",reg)]
        sys.exit(selftest(resto[0] if resto else None, reg))
    cmd=a[0]
    if cmd=="universe":
        repo=a[1]; ensure_repo(repo); sha=resolve_cut(repo,a[2],opt("--sha"))
        for f in universe(repo,sha): print(f)
        sys.exit(0)
    if cmd=="identity":
        repo=a[1]; ensure_repo(repo); sha=resolve_cut(repo,a[2],opt("--sha"))
        print(json.dumps(analyze(repo,sha,a[3]), ensure_ascii=False, indent=2)); sys.exit(0)
    if cmd=="metricas":   # repo cortes.json seleccion run_dir carpeta_sprint2 salida
        sys.exit(evidencia_metricas(a[1],a[2],a[3],a[4],a[5],a[6]))
    if cmd=="comparar":   # run_dir_1 run_dir_2 [--csv salida.csv]
        sys.exit(comparar(a[1],a[2],opt("--csv")))
    if cmd=="huellas":    # carpeta run/ dentro de un clon (verifica Git HEAD y bytes descargados)
        sys.exit(huellas(a[1]))
    if cmd=="verificar":
        sys.exit(verificar(a[1]))                       # carpeta run/ (no requiere Git)
    if cmd=="cortes":
        sys.exit(evidencia_cortes(a[1],a[2],a[3],a[4],a[5]))   # repo cortes.json seleccion run_dir salida
    if cmd=="casos":
        sys.exit(casos(a[1], opt("--lang-repo")))   # salida [--lang-repo repos/commons-lang]
    if cmd=="run":
        sys.exit(run(a[1],a[2],a[3],a[4]))   # repo cortes.json seleccion_enfoque.txt salida
    die(f"comando desconocido: {cmd}",2)
