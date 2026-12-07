(require '[clojure.edn :as edn]
         '[clojure.string :as string]
         '[elle.list-append :as append-check]
         '[jepsen.history :as history])

(let [output System/out]
  (.println output "ready\telle-0.2.8")
  (.flush output)
  (doseq [line (line-seq (java.io.BufferedReader. *in*))]
    (try
      (let [{:keys [model events]} (edn/read-string line)
            report (append-check/check
                     {:consistency-models [model]
                      :cycle-search-timeout 1200}
                     (history/history events))
            verdict (case (:valid? report) true "pass" false "fail" "unknown")
            tags (string/join "," (sort (map name (or (:anomaly-types report) []))))]
        (.println output (str verdict "\t" tags "\t" (pr-str report))))
      (catch Throwable err
        (.println output (str "error\t" (.getName (class err)) "\t" (pr-str (.getMessage err))))))
    (.flush output)))
(shutdown-agents)
