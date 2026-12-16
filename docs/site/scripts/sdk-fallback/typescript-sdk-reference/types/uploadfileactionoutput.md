# UploadFileActionOutput

```typescript
export type UploadFileActionOutput = {
    /**
     * Type
     */
    type?: 'upload_file';
    /**
     * Category
     */
    category?: string;
    /**
     * Description
     */
    description?: string;
    /**
     * Id
     */
    id?: string;
    /**
     * Selector
     */
    selector?: string | NodeSelectors | null;
    /**
     * Press Enter
     */
    press_enter?: boolean | null;
    /**
     * Text Label
     */
    text_label?: string | null;
    /**
     * Accessible Name
     */
    accessible_name?: string | null;
    /**
     * Timeout
     *
     * Action timeout in milliseconds
     */
    timeout?: number;
    /**
     * File Path
     */
    file_path: string;
};
```

## Fields
- **`type`** (`"upload_file" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`id`** (`string | undefined`)
- **`selector`** (`string | NodeSelectors | null | undefined`)
- **`press_enter`** (`boolean | null | undefined`)
- **`text_label`** (`string | null | undefined`)
- **`accessible_name`** (`string | null | undefined`)
- **`timeout`** (`number | undefined`) — Action timeout in milliseconds
- **`file_path`** (`string`, required)

## Related types

- `NodeSelectors`
