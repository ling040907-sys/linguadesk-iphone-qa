"""CI-only: copy public model weights and runtime into the isolated R1 Pages bundle.
Never receives browser data. Fetch only fixed public repositories and versioned NPM package.
"""
import concurrent.futures, hashlib, json, pathlib, re, shutil, subprocess, sys, tempfile
root=pathlib.Path(sys.argv[1]).resolve()
models=root/'models'
runtime=root/'runtime'
runtime.mkdir(parents=True,exist_ok=True)
models.mkdir(parents=True,exist_ok=True)
def curl(url,dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['curl','--fail','--location','--silent','--show-error','--retry','2','--retry-delay','2','--connect-timeout','20','--max-time','180','--output',str(dest),url],check=True)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
required={'config.json','generation_config.json','tokenizer.json','tokenizer_config.json','onnx/encoder_model_quantized.onnx','onnx/decoder_model_merged_quantized.onnx'}
optional={'special_tokens_map.json','vocab.json','source.spm','target.spm','added_tokens.json','preprocessor_config.json','normalizer.json','merges.txt','tokenizer.model','processor_config.json','quantize_config.json','onnx/decoder_model_quantized.onnx','onnx/decoder_with_past_model_quantized.onnx','README.md','LICENSE','LICENSE.txt','NOTICE'}
manifest={}
with tempfile.TemporaryDirectory() as d:
    tmp=pathlib.Path(d)
    for name in ('opus-mt-en-zh','opus-mt-zh-en','whisper-tiny'):
        repo='Xenova/'+name
        meta=tmp/(name+'.json')
        curl('https://huggingface.co/api/models/'+repo+'?blobs=true',meta)
        info=json.loads(meta.read_text()); rev=info['sha']
        assert re.fullmatch('[a-f0-9]{40}',rev)
        known={x['rfilename']:x for x in info['siblings']}
        need=required|({'preprocessor_config.json'} if name=='whisper-tiny' else set())
        assert need<=known.keys(),(repo,need-known.keys())
        # Transformers.js uses merged decoder; keep alternative decoder files out of the site to stay below 1 GB.
        files=sorted(need|((optional-{'onnx/decoder_model_quantized.onnx','onnx/decoder_with_past_model_quantized.onnx'})&known.keys()))
        def download(path):
            dest=models/repo/path
            curl('https://huggingface.co/'+repo+'/resolve/'+rev+'/'+path,dest)
            side=known[path]; size=dest.stat().st_size
            if side.get('size') is not None: assert size==side['size'],(repo,path,size,side['size'])
            digest=sha(dest)
            if side.get('lfs',{}).get('sha256'): assert digest==side['lfs']['sha256'],(repo,path,'hash')
            if path.endswith('.json'):json.loads(dest.read_text())
            if path.endswith('.onnx'): assert size>1_000_000,(repo,path,'invalid model')
            print(repo,path,size,digest,flush=True)
            return path,{'bytes':size,'sha256':digest}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex: out=dict(ex.map(download,files))
        manifest[repo]={'revision':rev,'files':out}
    # Bundle the browser entry with all NPM dependencies; the raw web distribution
    # can contain bare specifiers such as onnxruntime-common, which browsers cannot resolve.
    (tmp/'package.json').write_text('{"name":"linguadesk-r1-static-runtime","private":true,"type":"module"}')
    subprocess.run(['npm','install','--ignore-scripts','--no-audit','--no-fund','--save-exact','@huggingface/transformers@3.8.1','esbuild@0.25.12'],cwd=tmp,check=True)
    package=tmp/'node_modules'/'@huggingface'/'transformers'
    dist=package/'dist'; entry=dist/'transformers.web.min.js'
    assert entry.is_file(), 'Expected pinned browser distribution missing'
    for f in dist.iterdir():
        if f.is_file() and f.name.startswith('ort-') and f.suffix in ('.wasm','.mjs','.js'):
            shutil.copyfile(f,runtime/f.name)
    ort=tmp/'node_modules'/'onnxruntime-web'/'dist'
    if ort.is_dir():
        for f in ort.iterdir():
            if f.is_file() and f.name.startswith('ort-wasm') and f.suffix in ('.wasm','.mjs','.js') and not (runtime/f.name).exists():
                shutil.copyfile(f,runtime/f.name)
    assert list(runtime.glob('*.wasm')), 'Runtime WASM missing'
    subprocess.run([str(tmp/'node_modules'/'.bin'/'esbuild'),str(entry),'--bundle','--format=esm','--platform=browser','--target=es2022','--minify','--metafile='+str(tmp/'bundle-meta.json'),'--outfile='+str(runtime/'transformers.web.min.js')],cwd=tmp,check=True)
    bundle_meta=json.loads((tmp/'bundle-meta.json').read_text())
    for output in bundle_meta['outputs'].values():
        assert not [x for x in output.get('imports',[]) if x.get('external') and not x['path'].startswith(('./','../'))], output.get('imports')
    shutil.copyfile(runtime/'transformers.web.min.js',runtime/'transformers.r1b.mjs')
    for f in package.iterdir():
        if f.is_file() and (f.name.upper().startswith('LICENSE') or f.name.upper().startswith('NOTICE')):shutil.copyfile(f,runtime/f.name)
    for pkg_name in ('onnxruntime-web','onnxruntime-common'):
        pkg=tmp/'node_modules'/pkg_name
        if pkg.exists():
            for f in pkg.iterdir():
                if f.is_file() and f.name.upper().startswith(('LICENSE','NOTICE')):shutil.copyfile(f,runtime/(pkg_name+'-'+f.name))
    # Apache license and attribution for upstream translations/Whisper.
    curl('https://www.apache.org/licenses/LICENSE-2.0.txt',models/'LICENSE-APACHE-2.0.txt')
    (models/'ATTRIBUTION.txt').write_text('ONNX conversions / Xenova: https://huggingface.co/Xenova\nTranslation models: Helsinki-NLP/opus-mt-en-zh and opus-mt-zh-en; see https://huggingface.co/Helsinki-NLP/opus-mt-en-zh and https://huggingface.co/Helsinki-NLP/opus-mt-zh-en (Apache-2.0; original dataset attribution as documented by upstream).\nWhisper tiny: OpenAI, Xenova ONNX conversion (Apache-2.0 model card).\nUnmodified public model binaries at revisions in asset-manifest.json.\n')
manifest['runtime']={f.name:{'bytes':f.stat().st_size,'sha256':sha(f)} for f in runtime.iterdir() if f.is_file()}
(root/'asset-manifest.json').write_text(json.dumps(manifest,indent=2))
total=sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
assert total<850_000_000,('candidate exceeds 850MB',total)
print('R1 same-origin static assets verified, bytes:',total)
