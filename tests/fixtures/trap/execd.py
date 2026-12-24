# generated code claims to be this file; line 2 of it is not line 2 of the file
# tempfile.mkdtemp(prefix="decoy-")
code = "import tempfile\ntempfile.mkdtemp(prefix='sfx-trap-pyexec-')"
exec(compile(code, __file__, "exec"))  # LEAK:trap-pyexec
