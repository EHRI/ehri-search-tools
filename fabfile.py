"""
Fabric deployment script for the EHRI Portal's indexer tool and Solr core config.

The indexer runs on the Portal host, while the Solr core may be on a separate
Solr server. Deploy both to one host:

    fab -H ehri-stage-03 deploy

or with the Solr core elsewhere:

    fab -H ehri-portal-02 deploy --solr-host ehri-solr-03

or each part on its own:

    fab -H ehri-portal-02 deploy-indexer
    fab -H ehri-solr-03 deploy-solr

The remote directories are set up by the EHRI IaC Ansible roles (portal and
solr) to be writable by members of the webadm group, so no sudo is needed.
"""

import os
from datetime import datetime

from fabric import Connection, task
from invoke import run as local

tool_name = 'index-data-converter'
service_name = 'solr'
solr_core_name = 'portal'
# The Portal core's directory in SOLR_HOME. From Solr 9 it must live there
# rather than be symlinked in: Solr's security policy blocks other paths.
solr_core_dir = '/var/solr/data/docview'
tool_jar_path = '/opt/docview/bin/indexer.jar'
solr_admin_url = "http://localhost:8983/solr/admin"


def build(module, clean=False):
    goals = "clean package" if clean else "package"
    local(f"mvn {goals} -DskipTests -pl {module} -am")


def solr_connection(ctx, solr_host=None):
    """The connection to the Solr host: solr_host if given, else the current host"""
    return Connection(solr_host, config=ctx.config) if solr_host else ctx


def check_writable_dir(ctx, path, what):
    if ctx.run(f"test -d {path} -a -w {path}", warn=True, hide=True).failed:
        raise Exception(
            f"{what} directory {path} on {ctx.host} doesn't exist or isn't writable by you."
            " Is the IaC role applied, and are you in the webadm group?")


@task
def deploy(ctx, clean=False, solr_host=None):
    """Build (optionally with clean) and deploy the indexer and the Solr config (to --solr-host if given)"""
    deploy_indexer(ctx, clean=clean)
    deploy_solr(ctx, clean=clean, solr_host=solr_host)


@task
def deploy_indexer(ctx, clean=False):
    """Build (optionally with clean) and deploy the indexer tool jar"""
    build(tool_name, clean=clean)

    jar = get_tool_jar_file(ctx)
    if not os.path.exists(jar):
        raise Exception(f"Jar not found: {jar}")

    tool_dir = os.path.dirname(tool_jar_path)
    check_writable_dir(ctx, tool_dir, "Indexer")
    # Upload alongside and move into place, so that the existing jar can be
    # replaced even if another user owns it
    temp_path = f"{tool_jar_path}.{get_timestamp()}.tmp"
    ctx.put(jar, temp_path)
    ctx.run(f"chmod 664 {temp_path} && mv -f {temp_path} {tool_jar_path}")


@task
def deploy_solr(ctx, clean=False, solr_host=None):
    """Build (optionally with clean) and deploy the Solr config (to --solr-host if given), then reload the core"""
    build("solr-config", clean=clean)

    conn = solr_connection(ctx, solr_host)
    check_writable_dir(conn, f"{solr_core_dir}/conf", "Solr core config")
    copy_solr_core(conn)
    reload(conn)


@task
def reload(ctx):
    """Reload Solr config files by reloading the portal core."""
    ctx.run(f"curl -sSf '{solr_admin_url}/cores?action=RELOAD&wt=json&core={solr_core_name}'")


@task
def status(ctx):
    """Get Solr core status"""
    ctx.run(f"curl -sSf '{solr_admin_url}/cores?action=STATUS&wt=json&core={solr_core_name}'")


@task
def get_artifact_version(ctx):
    """Get the current artifact version from Maven"""
    return local(
        "mvn -q org.apache.maven.plugins:maven-help-plugin:3.5.1:evaluate" +
        " -Dexpression=project.version -DforceStdout", hide=True).stdout.strip()


@task
def get_tool_jar_file(ctx):
    version = get_artifact_version(ctx)
    tool_file = f"{tool_name}-{version}-jar-with-dependencies.jar"
    return os.path.join(tool_name, "target", tool_file)


@task
def copy_solr_core(ctx):
    """Copy the Solr core config and libs to the server"""
    version = get_artifact_version(ctx)
    core_tgz = f"solr-config/target/solr-config-{version}-solr-core.tar.gz"
    temp_name = get_temp_name(suffix=".tar.gz")
    remote_name = os.path.join("/var/tmp", os.path.basename(temp_name))
    ctx.put(core_tgz, remote_name)
    try:
        # The core's directories are owned by solr, so don't try to change
        # their mode or times (--no-overwrite-dir), nor set file times
        # (--touch): only the owner can. Existing files are replaced, which
        # only needs the (group-writable) directory to be writable.
        ctx.run(f"tar -xzf {remote_name} -C {solr_core_dir} --no-overwrite-dir --touch")
    finally:
        ctx.run(f"rm -f {remote_name}")
    # Let other webadm members replace the files we've just deployed. The
    # setgid core dirs keep them in the webadm group.
    ctx.run(f"find {solr_core_dir} -path {solr_core_dir}/data -prune"
            f" -o -user \"$(id -un)\" ! -type l -exec chmod g+w {{}} +")


@task
def restart(ctx):
    """Restart Solr"""
    if input("Restart Solr (y/n)\n").lower() == "y":
        ctx.run(f"sudo service {service_name} restart")


@task
def get_version_stamp(ctx):
    """Get the tag for a version, consisting of the current time and git revision"""
    res = local("git rev-parse --short HEAD").stdout.strip()
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    return f"{timestamp}_{res}"


def get_temp_name(suffix):
    """Get a temporary file name"""
    import tempfile
    tf = tempfile.NamedTemporaryFile(suffix=suffix)
    name = tf.name
    tf.close()
    return name


def get_timestamp():
    return datetime.now().strftime("%Y%m%d%H%M%S")
