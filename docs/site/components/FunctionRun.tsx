import { ArrowRight, Braces, CheckCircle2, Globe, TvMinimal } from "lucide-react";
import { Icon } from "./Icon";
import styles from "./FunctionRun.module.css";

export function FunctionRun() {
  return (
    <figure className={styles.run}>
      <figcaption>
        <Icon name="python" /> page_title.py
        <span><CheckCircle2 size={14} aria-hidden /> Example run</span>
      </figcaption>
      <div className={styles.flow}>
        <div>
          <strong><Globe aria-hidden /> Input</strong>
          <code>url</code>
          <samp>https://example.com</samp>
        </div>
        <ArrowRight aria-hidden />
        <div className={styles.browser}>
          <strong><TvMinimal aria-hidden /> Cloud browser</strong>
          <div className={styles.window}>
            <div><i /><i /><i /></div>
            <b>Example Domain</b>
            <hr /><hr />
          </div>
        </div>
        <ArrowRight aria-hidden />
        <div>
          <strong><Braces aria-hidden /> Result</strong>
          <code>title</code>
          <samp>Example Domain</samp>
        </div>
      </div>
    </figure>
  );
}
