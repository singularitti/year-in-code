"""Classify changed Git paths from their names and repository language tags."""

from posixpath import splitext


# A curated path-only approximation. It does not apply Linguist's content,
# shebang, .gitattributes, or generated-file heuristics.
_EXTENSIONS = {
    'code': {
        'AppleScript': '.applescript .scpt',
        'Assembly': '.asm .s',
        'Batchfile': '.bat .cmd',
        'BitBake': '.bb .bbappend .bbclass',
        'C': '.c',
        'C#': '.cs',
        'C++': '.cc .cp .cpp .cxx .c++ .hh .hp .hpp .hxx .h++ .inl .ipp .tpp',
        'CMake': '.cmake',
        'Clojure': '.clj .cljs .cljc',
        'CoffeeScript': '.coffee .litcoffee',
        'Common Lisp': '.lisp .lsp',
        'Cuda': '.cu .cuh',
        'Crystal': '.cr',
        'Dart': '.dart',
        'Dockerfile': '.dockerfile .containerfile',
        'Elixir': '.ex .exs',
        'Emacs Lisp': '.el',
        'Erlang': '.erl .hrl',
        'F#': '.fsi .fsx',
        'Forth': '.forth .frt',
        'Fortran': '.f .for .f77 .ftn',
        'Fortran Free Form': '.f90 .f95 .f03 .f08',
        'GDB': '.gdb',
        'GDScript': '.gd',
        'GLSL': '.glsl .vert .frag .geom .comp .tesc .tese',
        'Go': '.go',
        'Gnuplot': '.gnuplot .gp',
        'Groovy': '.groovy .gradle',
        'HLSL': '.hlsl .hlsli',
        'Hack': '.hack .hhi',
        'Haskell': '.hs .lhs',
        'Hy': '.hy',
        'Inno Setup': '.isl',
        'Java': '.java',
        'JavaScript': '.js .mjs .cjs .jsx',
        'Julia': '.jl',
        'Jupyter Notebook': '.ipynb',
        'Kotlin': '.kt .kts',
        'LLVM': '.ll',
        'Lean': '.lean',
        'Lex': '.lex',
        'Lua': '.lua',
        'M4': '.m4',
        'MATLAB': '.mlx',
        'Makefile': '.make .mk',
        'Metal': '.metal',
        'NSIS': '.nsh .nsi',
        'Nim': '.nim .nims .nimble',
        'Nix': '.nix',
        'OCaml': '.ml .mli',
        'Objective-C++': '.mm',
        'OpenSCAD': '.scad',
        'PHP': '.php .php3 .php4 .php5 .phtml',
        'Pascal': '.pas .pp',
        'Perl': '.pm',
        'PowerShell': '.ps1 .psd1 .psm1',
        'Prolog': '.prolog',
        'Python': '.py .py3 .pyw .pyi',
        'QML': '.qml',
        'R': '.rscript',
        'Racket': '.rkt',
        'Raku': '.raku .rakumod .rakutest',
        'RenderScript': '.rsh',
        'Ruby': '.rb .rake .gemspec .ru',
        'Rust': '.rs',
        'SCSS': '.scss',
        'SQL': '.sql',
        'Scala': '.scala .sbt',
        'Scheme': '.scm .ss',
        'Scilab': '.sce .sci',
        'ShaderLab': '.shader',
        'Shell': '.sh .bash .zsh .ksh .bats',
        'Svelte': '.svelte',
        'Swift': '.swift',
        'Starlark': '.bzl .bazel',
        'SystemVerilog': '.sv .svh',
        'Tcl': '.tcl .tk',
        'TypeScript': '.ts .tsx .cts .mts',
        'VBA': '.vba',
        'VHDL': '.vhd .vhdl',
        'Vim Script': '.vim',
        'Visual Basic .NET': '.vb',
        'Vue': '.vue',
        'WebAssembly': '.wat',
        'Wolfram Language': '.wl .wls',
        'Zig': '.zig .zon',
        'fish': '.fish',
    },
    'markup': {
        'CSS': '.css',
        'Go Template': '.gohtml .gotmpl',
        'HTML': '.htm .html .xhtml',
        'HTML+ERB': '.erb .rhtml',
        'Handlebars': '.hbs .handlebars',
        'Jinja': '.jinja .jinja2 .j2',
        'Less': '.less',
        'Pug': '.pug',
        'PostScript': '.ps .eps',
        'Sass': '.sass',
        'Smarty': '.smarty',
        'TeX': '.tex .ltx .sty .cls .dtx .ins',
        'Typst': '.typ',
        'XML': '.xml .xsd .xsl .xslt .svg .plist',
    },
    'data': {
        'BibTeX': '.bib',
        'CSV': '.csv',
        'Diff': '.diff .patch',
        'edn': '.edn',
        'GraphQL': '.graphql .graphqls .gql',
        'HCL': '.hcl .tf .tfvars',
        'INI': '.ini',
        'JSON': '.json .jsonl .geojson',
        'JSON with Comments': '.jsonc',
        'Protocol Buffer': '.proto',
        'Mermaid': '.mermaid .mmd',
        'TOML': '.toml',
        'TSV': '.tsv',
        'YAML': '.yaml .yml',
    },
    'prose': {
        'AsciiDoc': '.adoc .asciidoc',
        'Markdown': '.md .markdown .mkd .mdown',
        'MDX': '.mdx',
        'Org': '.org',
        'RMarkdown': '.rmd',
        'Rich Text Format': '.rtf',
        'Roff': '.roff .man',
        'Text': '.txt',
        'reStructuredText': '.rst',
    },
}
_BY_EXTENSION = {
    extension: (language, category)
    for category, languages in _EXTENSIONS.items()
    for language, extensions in languages.items()
    for extension in extensions.split()
}

_NAMES = {
    'CMakeLists.txt': ('CMake', 'code'),
    'Containerfile': ('Dockerfile', 'code'),
    'Dockerfile': ('Dockerfile', 'code'),
    'GNUmakefile': ('Makefile', 'code'),
    'Jamfile': ('JAM', 'code'),
    'Jenkinsfile': ('Groovy', 'code'),
    'Makefile': ('Makefile', 'code'),
    'makefile': ('Makefile', 'code'),
    'meson.build': ('Meson', 'code'),
    'meson_options.txt': ('Meson', 'code'),
    'SConscript': ('Python', 'code'),
    'SConstruct': ('Python', 'code'),
    '.bashrc': ('Shell', 'code'),
    '.bash_profile': ('Shell', 'code'),
    '.profile': ('Shell', 'code'),
    '.zshrc': ('Shell', 'code'),
    '.gdbinit': ('GDB', 'code'),
    '.gitignore': ('Ignore List', 'data'),
    '.dockerignore': ('Ignore List', 'data'),
    '.gitattributes': ('Git Attributes', 'data'),
    '.gitmodules': ('Git Config', 'data'),
    '.editorconfig': ('EditorConfig', 'data'),
    'go.mod': ('Go Module', 'data'),
    'go.sum': ('Go Checksums', 'data'),
    'justfile': ('Just', 'code'),
    'Justfile': ('Just', 'code'),
    **{
        name: ('Ruby', 'code')
        for name in (
            'Appfile', 'Berksfile', 'Brewfile', 'Capfile', 'Dangerfile', 'Fastfile',
            'Gemfile', 'Guardfile', 'Podfile', 'Rakefile', 'Vagrantfile',
        )
    },
    **{
        name: ('Text', 'prose')
        for name in (
            'AUTHORS', 'CHANGELOG', 'CONTRIBUTING', 'COPYING', 'HISTORY',
            'LICENSE', 'NEWS', 'NOTICE', 'README', 'SECURITY',
        )
    },
}

# Resolve these extensions only with a single matching repository language.
# Header and source languages can have independent tags in GitHub metadata.
_AMBIGUOUS = {
    '.bas': {'Classic Visual Basic', 'FreeBasic', 'VBA'},
    '.cl': {'Common Lisp', 'OpenCL'},
    '.d': {'D', 'DTrace'},
    '.fs': {'F#', 'Forth', 'GLSL'},
    '.h': {'C', 'C++', 'Objective-C', 'Objective-C++'},
    '.inc': {'Assembly', 'C', 'C++', 'HTML', 'PHP', 'Pascal'},
    '.iss': {'Inno Setup'},
    '.l': {'Common Lisp', 'Lex'},
    '.m': {'MATLAB', 'Mathematica', 'Mercury', 'Objective-C', 'Wolfram Language'},
    '.nb': {'Mathematica', 'Wolfram Language'},
    '.p': {'OpenEdge ABL', 'Pascal'},
    '.pl': {'Perl', 'Prolog'},
    '.pro': {'IDL', 'Prolog', 'QMake'},
    '.r': {'R', 'Rebol'},
    '.sc': {'Scala', 'SuperCollider'},
    '.v': {'Coq', 'V', 'Verilog'},
}
_AMBIGUOUS_MARKUP = {'HTML'}
_VENDORED = {
    '.bundle', '.cabal-sandbox', '.direnv', '.ipynb_checkpoints', '.pio',
    '.tox', '.venv', 'node_modules', 'third-party', 'third_party', 'vendor',
    'vendored',
}
_GENERATED_SUFFIXES = (
    '.aux', '.bbl', '.blg', '.lock', '.map', '.min.css', '.min.js',
    '.pb.go', '.pyc', '.pyo', '_pb2.py', '_pb2_grpc.py',
)
_GENERATED_NAMES = {'package-lock.json', 'shrinkwrap.yaml', 'npm-shrinkwrap.json'}


def classify(path: str, repo_languages: set[str]) -> tuple[str, str]:
    """Return a language (or an empty string) and category for a Git path.

    Use the original case to recognize a few established names. Match other
    extensions case-insensitively. Consult current repository tags only for
    ambiguous extensions where exactly one plausible tag is present.
    """
    *directories, name = path.split('/')
    lowered = name.lower()
    if (
        any(part.lower() in _VENDORED for part in directories)
        or lowered in _GENERATED_NAMES
        or lowered.endswith(_GENERATED_SUFFIXES)
    ):
        return '', 'excluded'
    if name in _NAMES:
        return _NAMES[name]
    if name.startswith(('Dockerfile.', 'Containerfile.')):
        return 'Dockerfile', 'code'
    if name.startswith('Makefile.'):
        return 'Makefile', 'code'

    extension = splitext(name)[1]
    if extension == '.R':
        return 'R', 'code'
    extension = extension.lower()
    if extension in _AMBIGUOUS:
        matches = _AMBIGUOUS[extension].intersection(repo_languages)
        if len(matches) != 1:
            return '', 'unknown'
        language = matches.pop()
        return language, 'markup' if language in _AMBIGUOUS_MARKUP else 'code'
    return _BY_EXTENSION.get(extension, ('', 'unknown'))
