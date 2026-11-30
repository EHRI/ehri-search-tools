[![Java CI with Maven](https://github.com/EHRI/ehri-search-tools/actions/workflows/CI.yml/badge.svg)](https://github.com/EHRI/ehri-search-tools/actions/workflows/CI.yml)

# EHRI Solr Configuration & Tools

This project contains:

* [A test harness for EHRI's Solr search engine configuration](solr-config/README.md)
* [A tool for converting data from the EHRI rest backend to Solr format](index-data-converter/README.md)

The test harness also provides for building a tar file containing the additional libraries Solr requires
given our configuration (language detection, Polish stemming, etc). Currently these can not be automatically
deployed.

## Building:

To build both a standalone jar for the indexer tool, and the set of auxiliary Solr libraries, run:

```
mvn package
```

To build one or other of the modules, use `-pl <module-name>`, i.e:

```
mvn package -pl index-data-converter # will generate the jar indexer/target/index-data-converter-1.0.2-jar-with-dependencies.jar
```

or

```
mvn package -pl solr-config # will generate the tar solr-config/target/solr-config-1.0.2-solr-core.tar.gz
```

The `fabfile.py` handles some deployment tasks, viewable by running `fab --list`. These include:

```
    deploy          Build and deploy the indexer and the Solr config (to --solr-host if given)
    deploy-indexer  Build and deploy the indexer jar to the Portal host
    deploy-solr     Build and deploy the Solr config (to --solr-host if given), then reload the core
    reload          Reload the portal core
    status          Get the portal core's status
```

The indexer goes to `/opt/docview/bin/indexer.jar` on the Portal host, and the
Solr config to the core in `/var/solr/data/docview` on the Solr host. When Solr
is on a separate server, give it with `--solr-host`:

```
fab -H ehri-stage-03 deploy                               # both on one host
fab -H ehri-portal-02 deploy --solr-host ehri-solr-03     # Solr elsewhere
```

Both directories are set up by the EHRI IaC Ansible roles to be writable by
the `webadm` group, so you need to be a member of it, but don't need sudo.
