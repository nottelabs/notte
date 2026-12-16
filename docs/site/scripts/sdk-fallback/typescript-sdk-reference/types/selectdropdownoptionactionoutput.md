# SelectDropdownOptionActionOutput

```typescript
export type SelectDropdownOptionActionOutput = {
    /**
     * Type
     */
    type?: 'select_dropdown_option';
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
     * Value
     */
    value: string;
};
```

## Fields
- **`type`** (`"select_dropdown_option" | undefined`)
- **`category`** (`string | undefined`)
- **`description`** (`string | undefined`)
- **`id`** (`string | undefined`)
- **`selector`** (`string | NodeSelectors | null | undefined`)
- **`press_enter`** (`boolean | null | undefined`)
- **`text_label`** (`string | null | undefined`)
- **`accessible_name`** (`string | null | undefined`)
- **`timeout`** (`number | undefined`) — Action timeout in milliseconds
- **`value`** (`string`, required)

## Related types

- `NodeSelectors`
