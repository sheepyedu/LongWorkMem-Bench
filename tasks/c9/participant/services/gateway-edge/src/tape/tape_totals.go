package tape

import (
	"errors"
)

func (c *control) observe(line string) {
	c.digest.Write([]byte(line))
	c.digest.Write([]byte{'\n'})
}

func (c *control) add(row map[string]any) error {
	units := row["gross_minor"].(int64)
	switch row["action"] {
	case "reverse":
		units = -units
	case "cancel":
		units = 0
	}
	// Detail widths and the batch cardinality bound keep accumulated principal inside int64.
	c.count++
	if c.count > 1024 {
		return errors.New("more than 1024 records in a cash file")
	}
	c.principal += units
	return nil
}
