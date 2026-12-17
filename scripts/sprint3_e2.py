# -*- coding: utf-8 -*-
"""
sprint3_e2.py — Reconstrucción histórica E2 con identidad por episodios y cohortes as-of.
Sprint 3A (William). Diseño FAIL-CLOSED: ante repo/tag/SHA inválidos o invariantes no
satisfechas, ABORTA con código != 0 y NO promueve ningún resultado consumible.

Novedades frente a Sprint 2:
  A1  valida repo + tag + SHA esperado y su CORRESPONDENCIA; distingue error de Git de ruta
      ausente; escribe en un directorio de STAGING y lo PROMUEVE a la salida sólo si todas
      las invariantes pasan; conserva hashes SHA-256 COMPLETOS.
  A2  clasifica cada evento (alta, renombre, movimiento, baja, copia, reintroducción,
      indeterminado) y asigna episode_id; NO cruza un borrado para contar historia
      (una reintroducción no hereda la historia del archivo eliminado).
  A3  obtiene el UNIVERSO elegible del árbol de cada corte (no selecciona desde T5).

Comandos:
  sprint3_e2.py universe   <repo> <tag|sha> [--sha SHA_ESPERADO]
  sprint3_e2.py identity   <repo> <tag|sha> <path> [--sha SHA_ESPERADO]
  sprint3_e2.py run        <repo> <cortes.json> <salida>
  sprint3_e2.py --selftest [carpeta_fixture]
cortes.json: {"T3":{"tag":"rel/commons-lang-3.18.0","sha":"5b59..."}, ...}

Salidas: 0 ok · 2 precondición/Git · 3 invariante · 4 autoprueba.
"""
import subprocess, sys, os, json, hashlib, tempfile, shutil

def die(msg, code=2):
    sys.stderr.write(f"ERROR[{code}]: {msg}\n"); sys.exit(code)

def git_raw(repo, *args):
    return subprocess.run(["git","-C",repo,*args], capture_output=True, text=True)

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

# ---------- A2: identidad por episodios ----------
def path_events_exact(repo, sha, path):
    """Altas/bajas del PATH EXACTO (sin --follow) hasta el corte, cronológicas.
       Sin --follow, un renombre-hacia-el-path se ve como una alta (A) de ese path."""
    raw = git(repo,"log","--reverse","--name-status","--diff-filter=AD",
              "--format=@@%H|%cs", sha, "--", path)
    ev=[]; cur=None
    for ln in raw.splitlines():
        if ln.startswith("@@"):
            h,d=ln[2:].split("|"); cur=(h,d)
        elif ln.strip() and cur:
            ev.append((cur[0],cur[1],ln.split("\t")[0]))   # 'A' o 'D'
    return ev

def born_by_rename(repo, birth_sha, path):
    """Si el commit de nacimiento renombró OTRO archivo hacia este path, devuelve el origen.
       Se mira el commit completo (sin pathspec): el renombre sólo se detecta viendo ambos lados."""
    out = git(repo,"show","--name-status","-M90%","--format=", birth_sha)
    for ln in out.splitlines():
        p=ln.split("\t")
        if p and p[0].startswith("R") and len(p)>=3 and p[2]==path:
            return p[1]
    return None

def walk_back(repo, sha, path, max_hops=20):
    """Camina la identidad hacia atrás por renombres (que --follow no sigue de forma fiable).
       Devuelve (live_birth_sha, live_birth_path, hubo_baja_antes_del_nacimiento_vivo)."""
    cur_path=path; cur_ref=sha; seen_delete=False; live_sha=None; live_path=None
    for _ in range(max_hops):
        ev = path_events_exact(repo, cur_ref, cur_path)   # A/D del path exacto hasta cur_ref
        births=[i for i,e in enumerate(ev) if e[2]=="A"]
        if not births:
            break
        live_idx=births[-1]; birth=ev[live_idx]
        live_sha, live_path = birth[0], cur_path
        if any(i<live_idx for i,e in enumerate(ev) if e[2]=="D"):
            seen_delete=True; break                        # reintroducción en este mismo path
        origin = born_by_rename(repo, birth[0], cur_path)
        if origin:                                         # saltar al origen del renombre
            cur_path=origin; cur_ref=birth[0]+"^"; continue
        break                                              # alta verdadera, sin baja previa
    return live_sha, live_path, seen_delete

from datetime import date as _date
def _days(a,b):                                   # a,b = 'YYYY-MM-DD' ; devuelve a-b en días
    ya,ma,da=map(int,a.split('-')); yb,mb,db=map(int,b.split('-'))
    return (_date(ya,ma,da)-_date(yb,mb,db)).days

def episode_metrics(repo, sha, cut_date, path, live_sha, live_path, reintro):
    """Las 6 métricas del EPISODIO VIVO, acotadas (una reintroducción no cruza la baja).
       Devuelve (prior, added, deleted, churn, days_since, contrib, set(shas))."""
    raw = git(repo,"log","--follow","-M90%","--numstat","--format=@@%H|%cs|%an", sha, "--", path)
    commits=[]; cur=None; add=dele=0
    for ln in raw.splitlines():
        if ln.startswith("@@"):
            if cur: commits.append((cur[0],cur[1],cur[2],add,dele))
            h,d,a=ln[2:].split("|",2); cur=(h,d,a); add=dele=0
        elif ln.strip() and cur:
            q=ln.split("\t")
            if len(q)>=2 and q[0].isdigit() and q[1].isdigit(): add+=int(q[0]); dele+=int(q[1])
    if cur: commits.append((cur[0],cur[1],cur[2],add,dele))
    if reintro:                                   # excluir los commits previos a la re-alta
        pre=set(git(repo,"log","--format=%H", f"{live_sha}^","--",live_path).splitlines())
        live=[c for c in commits if c[0] not in pre]
    else:
        live=commits
    if not live: return 0,0,0,0,None,0,set()
    added=sum(c[3] for c in live); deleted=sum(c[4] for c in live)
    contrib=len(set(c[2] for c in live))
    last=max(c[1] for c in live)
    dsc=_days(cut_date,last) if cut_date else None
    return len(live),added,deleted,added+deleted,dsc,contrib,set(c[0] for c in live)

def analyze(repo, sha, path, cut_date=None):
    """Identidad por episodios + las 6 métricas del episodio vivo.
       Renombre = CONTINUACIÓN; reintroducción (alta tras baja, aun a través de renombres) abre
       episodio nuevo y NO hereda la historia del archivo eliminado.
       artifact_id = raíz de identidad (estable, independiente del orden de entrada y del path actual)."""
    exists = path_in_tree(repo, sha, path)
    ev = path_events_exact(repo, sha, path)
    empty={"lines_added":"","lines_deleted":"","churn":"","days_since_last_change":"",
           "distinct_contributors":"","prior_commits_follow":"","commit_shas":[]}
    if not exists:
        had_delete = any(e[2]=="D" for e in ev)
        return {"path":path,"artifact_id":"","eligibility_status":"no_elegible",
                "motivo":"eliminado" if had_delete else "no_nacido",
                "identity_status":"n/a","episode_id":"","change_type":"","prior_commits":"",**empty}
    births=[i for i,e in enumerate(ev) if e[2]=="A"]
    full=_count_follow(repo,sha,path)
    if not births:
        return {"path":path,"artifact_id":path,"eligibility_status":"elegible","motivo":"",
                "identity_status":"indeterminado","episode_id":path+"#ep?",
                "change_type":"indeterminado","prior_commits":full,**empty}
    birth=ev[births[-1]]
    origin = born_by_rename(repo, birth[0], path)
    if origin:
        live_sha, live_path, reintro = walk_back(repo, sha, path)
    else:
        live_sha, live_path = birth[0], path
        reintro = any(i<births[-1] for i,e in enumerate(ev) if e[2]=="D")
    if reintro:
        identity="indeterminado_reintroduccion"
        change_type="reintroduccion" + (" (cadena de renombres)" if origin else ""); ep_n=2
    elif origin:
        identity="sustentada_renombre"; change_type=f"renombre/movimiento (desde {origin})"; ep_n=1
    else:
        identity="sustentada"; change_type="alta"; ep_n=1
    pc,add,dele,ch,dsc,contrib,shas = episode_metrics(repo,sha,cut_date,path,live_sha,live_path,reintro)
    identity_root = live_path                      # id estable: raíz de la identidad
    return {"path":path,"artifact_id":identity_root,"eligibility_status":"elegible","motivo":"",
            "identity_status":identity,"episode_id":f"{identity_root}#ep{ep_n}",
            "change_type":change_type,
            "prior_commits":pc, "prior_commits_follow":full,
            "lines_added":add,"lines_deleted":dele,"churn":ch,
            "days_since_last_change":dsc,"distinct_contributors":contrib,"commit_shas":sorted(shas or [])}

def _count_follow(repo, sha, path):
    return len(git(repo,"log","--oneline","--follow","-M90%", sha, "--", path).splitlines())

# ---------- A1: ejecución con staging -> promote ----------
def sha256_full(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(8192),b""): h.update(b)
    return h.hexdigest()
def write_csv(path, header, rows):
    import csv
    with open(path,"w",newline="",encoding="utf-8") as f:
        w=csv.writer(f); w.writerow(header); w.writerows(rows)

def run(repo, cortes_json, focus_sel, outdir):
    """A3: universo elegible por corte (todo el árbol). A2/A4: detalle de identidad y
       prior_commits para la selección de enfoque (casos de desarrollo/regresión)."""
    ensure_repo(repo)
    cortes = json.load(open(cortes_json, encoding="utf-8"))
    if not cortes: die("plan de cortes vacío: no hay cortes que generar (insumo incompleto)",2)
    resolved={name: resolve_cut(repo, spec.get("tag") or spec.get("sha"), spec.get("sha"))
              for name,spec in cortes.items()}
    focus=[l.strip() for l in open(focus_sel, encoding="utf-8") if l.strip()]
    if not focus: die("selección de enfoque vacía: no hay rutas que analizar (insumo incompleto)",2)
    dup=sorted({p for p in focus if focus.count(p)>1})
    if dup: die(f"rutas duplicadas en la selección (clave en conflicto, no se publica): {dup}",2)
    staging = tempfile.mkdtemp(prefix="stg_")
    try:
        manifest={"repo":os.path.abspath(repo),"cortes":{},"salidas":{},
                  "regla_identidad":"episodios por alta/baja/renombre; reintroduccion no hereda historia; prior_commits del episodio vivo",
                  "nota_cohorte":"la seleccion de enfoque es de desarrollo/regresion (no muestra confirmatoria); el universo elegible se deriva del arbol de cada corte"}
        # A3: universo por corte (rápido: todo el árbol)
        for name,sha in resolved.items():
            uni = universe(repo, sha)
            write_csv(os.path.join(staging,f"E2_UNIVERSO_{name}.csv"),
                      ["corte","decision_sha","path_at_decision","en_arbol"],
                      [[name,sha,p,"SI"] for p in uni])
            manifest["cortes"][name]={"sha":sha,"universo_java":len(uni)}
        # A4: dataset E2 completo (formato de contrato) + diferencias vs método heredado, por corte
        project=os.path.basename(os.path.normpath(repo))
        hdr=["project_id","artifact_id","episode_id","path_at_decision","decision_sha","decision_time",
             "eligibility_status","motivo","identity_status","change_type",
             "prior_commits","lines_added","lines_deleted","churn","days_since_last_change",
             "distinct_contributors","prior_commits_follow_heredado"]
        detail=[]; difs=[]
        for name,sha in resolved.items():
            cut_date=git(repo,"show","-s","--format=%cs",sha).strip()
            for p in focus:
                a=analyze(repo, sha, p, cut_date=cut_date)
                detail.append([project,a["artifact_id"],a["episode_id"],p,sha,cut_date,
                               a["eligibility_status"],a["motivo"],a["identity_status"],a["change_type"],
                               a["prior_commits"],a["lines_added"],a["lines_deleted"],a["churn"],
                               a["days_since_last_change"],a["distinct_contributors"],a["prior_commits_follow"]])
                if a["eligibility_status"]=="elegible" and a["prior_commits"]!=a["prior_commits_follow"]:
                    difs.append([name,sha,p,a["identity_status"],a["prior_commits"],a["prior_commits_follow"],
                                 int(a["prior_commits_follow"])-int(a["prior_commits"])])
        write_csv(os.path.join(staging,"E2_DATASET_CONTRATO.csv"), hdr, detail)
        write_csv(os.path.join(staging,"E2_DIFERENCIAS_vs_HEREDADO.csv"),
                  ["corte","decision_sha","path_at_decision","identity_status",
                   "prior_commits_nuevo","prior_commits_heredado","sobre_atribucion"], difs)
        # clave + registro de identidad que consume Yatana (E3)
        write_csv(os.path.join(staging,"E2_REGISTRO_IDENTIDAD.csv"),
                  ["project_id","artifact_id","episode_id","decision_sha","path_at_decision","identity_status"],
                  [[r[0],r[1],r[2],r[4],r[3],r[8]] for r in detail if r[6]=="elegible"])
        # invariante: fila elegible nunca con prior_commits<1
        bad=[r for r in detail if r[6]=="elegible" and (r[10]=="" or int(r[10])<1)]
        if bad: die(f"invariante: filas elegibles con prior_commits<1: {[(r[0],r[3]) for r in bad]}",3)
        for f in sorted(os.listdir(staging)):
            manifest["salidas"][f]=sha256_full(os.path.join(staging,f))
        json.dump(manifest, open(os.path.join(staging,"RUN_MANIFEST.json"),"w",encoding="utf-8"),
                  indent=2, ensure_ascii=False)
        # A1: promoción ATÓMICA. La salida válida previa se conserva hasta que la nueva
        # esté completa; si la activación falla, se restaura la previa (nunca se queda sin salida).
        os.makedirs(outdir, exist_ok=True)
        run_dir=os.path.join(outdir,"run"); new_dir=run_dir+".new"; bak_dir=run_dir+".bak"
        if os.path.isdir(new_dir): shutil.rmtree(new_dir)
        shutil.move(staging, new_dir)                      # nueva salida lista, aún no activa
        if os.path.isdir(bak_dir): shutil.rmtree(bak_dir)
        if os.path.isdir(run_dir): os.rename(run_dir, bak_dir)   # preserva la válida previa
        try:
            os.rename(new_dir, run_dir)                     # activación
        except Exception as e:
            if os.path.isdir(bak_dir): os.rename(bak_dir, run_dir)   # restaura la previa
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
        r=subprocess.run(["git","-C",dest,*args],capture_output=True,text=True,env=env)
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

# ---------- AUTOPRUEBA (positivas + negativas) sobre el fixture ----------
def selftest(fixdir=None):
    fixdir = fixdir or os.path.join(tempfile.mkdtemp(prefix="fix_"),"repo")
    build_fixture_py(fixdir)
    R=fixdir; cases=[]
    def chk(name, cond): cases.append((name, bool(cond)))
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
    # A1 negativas (fail-closed): deben abortar -> las corremos como subproceso
    me=os.path.abspath(__file__)
    def rc(args): return subprocess.run([sys.executable,me,*args],capture_output=True,text=True).returncode
    chk("repo inexistente aborta", rc(["universe","/no/existe","cut-T1"])!=0)
    chk("tag/SHA inexistente aborta", rc(["universe",R,"cut-NADA"])!=0)
    chk("discrepancia tag/SHA aborta", rc(["universe",R,"cut-T1","--sha","0"*40])!=0)
    # A1 lectura de Git vs ausencia: una ruta ausente es False; un error de lectura ABORTA
    chk("ruta ausente en el arbol = False (no error)", path_in_tree(R,T1,"NoExiste.java")==False)
    def _exits(fn):
        try: fn(); return False
        except SystemExit: return True
    chk("error de lectura de Git se detiene (no es no_nacido)",
        _exits(lambda: path_in_tree(R,"deadbeef"*5,"Alpha.java")))
    # A1 run(): insumos incompletos y rutas duplicadas se rechazan antes de publicar
    a1=tempfile.mkdtemp(prefix="a1_")
    def _wr(name, text):
        p=os.path.join(a1,name)
        with open(p,"w",newline="\n") as f: f.write(text)
        return p
    cj=_wr("cortes.json", json.dumps({"T1":{"sha":T1}}))
    cj_vacio=_wr("vacio.json","{}")
    fsel=_wr("focus.txt","Beta.java\n")
    sel_vacia=_wr("sel_vacia.txt","\n  \n")
    sel_dup=_wr("sel_dup.txt","Beta.java\nBeta.java\n")
    out=os.path.join(a1,"out")
    chk("plan de cortes vacio se rechaza", rc(["run",R,cj_vacio,fsel,out])!=0)
    chk("seleccion vacia se rechaza", rc(["run",R,cj,sel_vacia,out])!=0)
    chk("ruta duplicada en la seleccion se rechaza", rc(["run",R,cj,sel_dup,out])!=0)
    # A1 promocion atomica: una ejecucion fallida NO destruye la salida valida previa
    chk("ejecucion valida publica run/", rc(["run",R,cj,fsel,out])==0 and os.path.isdir(os.path.join(out,"run")))
    _m1=open(os.path.join(out,"run","RUN_MANIFEST.json"),encoding="utf-8").read()
    rc(["run",R,cj,sel_dup,out])   # intento fallido posterior
    _m2p=os.path.join(out,"run","RUN_MANIFEST.json")
    chk("fallo posterior conserva intacta la salida valida previa",
        os.path.isfile(_m2p) and open(_m2p,encoding="utf-8").read()==_m1
        and not os.path.isdir(os.path.join(out,"run.new")) and not os.path.isdir(os.path.join(out,"run.bak")))
    # A5 reproducibilidad / robustez
    r1=analyze(R,T3,"Gamma.java"); r2=analyze(R,T3,"Gamma.java")
    chk("dos corridas identicas (determinismo)", r1==r2)
    chk("artifact_id estable = raiz de identidad (Gamma -> Alpha)", g3["artifact_id"]=="Alpha.java")
    bt1=analyze(R,T1,"Beta.java"); dt2=analyze(R,T2,"Delta.java")
    chk("igual nº de commits (1) con distinto conjunto de SHAs",
        bt1["prior_commits"]==1 and dt2["prior_commits"]==1 and set(bt1["commit_shas"])!=set(dt2["commit_shas"]))
    c2sha=subprocess.run(["git","-C",R,"rev-list","-n1","cut-T2"],capture_output=True,text=True).stdout.strip()
    chk("detached HEAD / SHA crudo aceptado", universe(R,c2sha)==["Delta.java","Gamma.java"])
    chk("universo de T1 invariante ante commits posteriores", universe(R,T1)==["Alpha.java","Beta.java"])
    ok=all(c for _,c in cases)
    print("=== AUTOPRUEBA sprint3_e2.py (fixture controlado) ===")
    for n,c in cases: print(f"  [{'PASS' if c else 'FALLA'}] {n}")
    if not ok: sys.exit(4)
    print(f"AUTOPRUEBA: {len(cases)}/{len(cases)} PASS (positivas y negativas).")
    return 0

if __name__=="__main__":
    a=sys.argv[1:]
    def opt(flag):
        return a[a.index(flag)+1] if flag in a else None
    if not a: die("ver encabezado para uso",2)
    if a[0]=="--selftest":
        sys.exit(selftest(a[1] if len(a)>1 else None))
    cmd=a[0]
    if cmd=="universe":
        repo=a[1]; ensure_repo(repo); sha=resolve_cut(repo,a[2],opt("--sha"))
        for f in universe(repo,sha): print(f)
        sys.exit(0)
    if cmd=="identity":
        repo=a[1]; ensure_repo(repo); sha=resolve_cut(repo,a[2],opt("--sha"))
        print(json.dumps(analyze(repo,sha,a[3]), ensure_ascii=False, indent=2)); sys.exit(0)
    if cmd=="run":
        sys.exit(run(a[1],a[2],a[3],a[4]))   # repo cortes.json seleccion_enfoque.txt salida
    die(f"comando desconocido: {cmd}",2)
