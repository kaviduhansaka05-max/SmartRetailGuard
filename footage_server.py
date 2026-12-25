"""Compatibility entry for previous installations. Use Start.cmd normally."""
if __name__=='__main__':
    import runpy
    runpy.run_module('app',run_name='__main__')
