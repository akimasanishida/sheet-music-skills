from pkgutil import extend_path

__path__ = extend_path(__path__, __name__)      # another project may add modules in a `scoremidi/` folder of its own
