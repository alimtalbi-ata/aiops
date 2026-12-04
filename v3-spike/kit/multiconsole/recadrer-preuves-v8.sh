#!/usr/bin/env bash
# Editorial crop only. The three authenticated original PNGs are not modified.
set -euo pipefail
test "$#" -eq 5
base=$(realpath "$1"); glpi=$(realpath "$2"); n8n=$(realpath "$3"); mm=$(realpath "$4")
out=$(realpath -m "$5")
test ! -e "$out"
printf '%s  %s\n' \
'41528b2755a8792f3516ff8480da54a2c9bc50afeb19395f24836f1bfccf8f8a' "$base" \
'5b3a4c7da8742f7880c41887050c1178b31d9f92303f98438a4f58725b3972aa' "$glpi" \
'2513de47f848736d80d91c4a64ff6fcbf13f68dd1c68f6d3880580bb47692708' "$n8n" \
'01317bb5511f6135a9e341ea29bea02841a84a6c7857b8bd9cdc588faa1acf31' "$mm" | sha256sum -c -
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
cat > glpi-h.txt <<'EOF'
GLPI  /  Le ticket relie l’incident aux preuves
EOF
cat > glpi-s.txt <<'EOF'
Ticket n° 1 · RUN-78770B43CDDD8FD5 · LAB installé
EOF
cat > glpi-f.txt <<'EOF'
Détail du PNG original · Deux empreintes visibles · Ticket inchangé après capture
EOF
cat > n8n-h.txt <<'EOF'
n8n  /  Le déclencheur et le nœud d’admission
EOF
cat > n8n-s.txt <<'EOF'
LAB distinct · Éditeur seulement · Aucune exécution sur ce plan
EOF
cat > n8n-f.txt <<'EOF'
Détail du PNG original · Workflow V3N8NBOOTSTRAP01 · CI 47434890928
EOF
cat > mm-h.txt <<'EOF'
Mattermost  /  La réponse visible par l’opérateur
EOF
cat > mm-s.txt <<'EOF'
RUN-CI-CONTEXT · LAB source distinct · Une seule commande navigateur
EOF
cat > mm-f.txt <<'EOF'
Détail du PNG original · Cause UNKNOWN · Décision DENY · Deux preuves
EOF
fontdir=/usr/share/fonts/truetype/dejavu
{
  cat <<'EOF'
[0:v]split=3[v0][v1][v2];
[v0]trim=start=0:end=329,setpts=PTS-STARTPTS,setsar=1,format=yuv420p[a];
[v1]trim=start=336:end=351,setpts=PTS-STARTPTS,setsar=1,format=yuv420p[b];
[v2]trim=start=355:end=365,setpts=PTS-STARTPTS,setsar=1,format=yuv420p[c];
EOF
  for label in glpi n8n mm; do
    case "$label" in
      glpi) idx=1; crop=852:218:460:148; width=1720; y=306 ;;
      n8n) idx=2; crop=532:226:730:470; width=1430; y=258 ;;
      mm) idx=3; crop=1004:146:289:799; width=1720; y=390 ;;
    esac
    printf "[%s:v]crop=%s,scale=%s:-2:flags=lanczos,pad=1920:1080:(ow-iw)/2:%s:color=0x14283B,drawtext=fontfile=%s/DejaVuSans-Bold.ttf:textfile=%s-h.txt:x=100:y=70:fontsize=49:fontcolor=white,drawtext=fontfile=%s/DejaVuSans.ttf:textfile=%s-s.txt:x=100:y=152:fontsize=32:fontcolor=0xAAF4E8,drawtext=fontfile=%s/DejaVuSans.ttf:textfile=%s-f.txt:x=100:y=952:fontsize=28:fontcolor=0xD6E6F2,setsar=1,format=yuv420p[%s];\n" "$idx" "$crop" "$width" "$y" "$fontdir" "$label" "$fontdir" "$label" "$fontdir" "$label" "$label"
  done
  printf '%s\n' '[a][glpi][b][n8n][c][mm]concat=n=6:v=1:a=0[v]'
} > graph.txt
ffmpeg -v error -nostdin -n -i "$base" \
  -loop 1 -framerate 12 -t 7 -i "$glpi" \
  -loop 1 -framerate 12 -t 4 -i "$n8n" \
  -loop 1 -framerate 12 -t 7 -i "$mm" \
  -filter_complex_threads 1 -filter_complex_script graph.txt -map '[v]' -map '0:s:0' \
  -map_metadata -1 -c:v libx264 -preset veryfast -crf 18 -threads 2 -r 12 -c:s copy -movflags +faststart "$out"
ffprobe -v error -show_entries stream=codec_type,width,height:format=duration -of json "$out"
