set -eu
root=/models/images
hf=https://huggingface.co
while read -r sha path url; do
  [ -f "$root/$path" ] && continue
  mkdir -p "$(dirname "$root/$path")"
  echo "downloading $path"
  curl -fsSL --retry 5 --limit-rate 80M -o "$root/$path.part" "$hf/$url"
  echo "$sha  $root/$path.part" | sha256sum -c -
  mv "$root/$path.part" "$root/$path"
done <<EOF
8144a0182964aa8403ad6dbc011db837304167d235161b9aabaa8532e967314c diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors Comfy-Org/Qwen-Image-2.1/resolve/main/diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors
67d1659bfe71b89d50b45a4ad1a9e5b997e5bb16ce5da66a6a6167abd569e9e2 text_encoders/Qwen3VL-8B-Instruct-Q4_K_M.gguf Qwen/Qwen3-VL-8B-Instruct-GGUF/resolve/main/Qwen3VL-8B-Instruct-Q4_K_M.gguf
ca524100ebf825c9a870db1c580d03879e0da0ab2541697e2458e64891cf9d38 text_encoders/mmproj-Qwen3VL-8B-Instruct-F16.gguf Qwen/Qwen3-VL-8B-Instruct-GGUF/resolve/main/mmproj-Qwen3VL-8B-Instruct-F16.gguf
bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9 vae/qwen_image_2.1_vae_bf16.safetensors Comfy-Org/Qwen-Image-2.1/resolve/main/vae/qwen_image_2.1_vae_bf16.safetensors
af562de40a975439a0f55340221bf48c951e2fc5ad0e11df0bdd73c8091eefcf diffusion_models/flux-3-image-klein-Q8_0.gguf unsloth/flux-3-image-klein-GGUF/resolve/main/flux-3-image-klein-Q8_0.gguf
054721f478bc5fa6beffb7f38eae575d45298f88cbb8d2f83ef675a727863eb1 text_encoders/Qwen3VL-4B-Instruct-Q8_0.gguf Qwen/Qwen3-VL-4B-Instruct-GGUF/resolve/main/Qwen3VL-4B-Instruct-Q8_0.gguf
d64f3a68e1cc4f9f4e29b6e0da38a0204fe9a49f2d4053f0ec1fa1ca02f9c4b5 vae/flux2-vae.safetensors Comfy-Org/Flux-2-Dev/resolve/main/split_files/vae/flux2-vae.safetensors
EOF
