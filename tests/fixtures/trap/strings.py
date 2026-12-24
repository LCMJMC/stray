# generated code claims to be this file; its line 2 is only a string here
decoy = "tempfile.mkdtemp(prefix=1)"
code = "import tempfile\ntempfile.mkdtemp(prefix='sfx-trap-pystrings-')"
exec(compile(code, __file__, "exec"))  # LEAK:trap-pystrings
