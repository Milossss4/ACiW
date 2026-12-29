{{- define "workout-platform.labels" -}}
app.kubernetes.io/part-of: workout-platform
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end -}}
